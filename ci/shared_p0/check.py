#!/usr/bin/env python3
"""Additional P0 admission for a shared OmniRuntime. Never issues release approval."""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

SCHEMA = 'omni.shared-runtime-p0/1'
VERSION = '2026.12.29.7'
PROTOCOL = 'omni.device-hub/2'
ORDERS = ('wave_first', 'skill_first', 'cold_race')
ROLES = ('wave', 'skill')
CHECKS = (
    'wave_consent skill_consent wave_revoke skill_revoke cross_read_denied '
    'invalid_api_denied forgery_denied replay_denied clean_exit_survived '
    'crash_survived idle_rejoin no_reinstall'
).split()
UX = (
    'python_reused runtime_reused zero_duplicate_install '
    'no_redundant_steps no_feature_loss missing_guidance incompatible_guidance '
    'no_silent_install platform_policy_intact'
).split()
APP = r'[a-z][a-z0-9-]*(?:\.[a-z][a-z0-9-]*){2,6}/[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}/[a-f0-9]{64}'


class Blocked(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise Blocked(message)


def hexadecimal(value, size=64):
    return isinstance(value, str) and bool(re.fullmatch('[a-f0-9]{%d}' % size, value)) and int(value, 16) != 0


def integer(value, minimum=0):
    return type(value) is int and value >= minimum


def unique(items):
    obj = {}
    for key, val in items:
        require(key not in obj, 'duplicate JSON field')
        obj[key] = val
    return obj


def parse(data):
    def invalid(_):
        raise Blocked('nonfinite number')
    return json.loads(data, object_pairs_hook=unique, parse_constant=invalid)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def evaluate(doc, root, manifest, link, cycle, integration=False):
    require(doc['schema'] == SCHEMA and doc['version'] == VERSION and doc['protocol'] == PROTOCOL, 'wrong contract')
    require(isinstance(cycle, str) and cycle.strip() and cycle == doc['cycle'], 'wrong cycle')
    require(hexadecimal(manifest) and doc['manifest_sha256'] == manifest, 'wrong release manifest')
    require(hexadecimal(link) and link == doc['link_sha256'], 'wrong SDK pin')
    require(doc['platform'] in ('macOS','Windows'), 'platform not supported')
    require(doc['source'] in ('virtual','physical'), 'input type required')
    require(doc['mode'] in ('integration','native'), 'mock or unknown mode')
    require(doc['mode'] == 'native' or integration, 'native evidence missing')
    root = root.resolve()
    cited = set()

    def evidence(row, tokens, png=False):
        raw = Path(row['evidence'])
        require(raw.parts and not raw.is_absolute() and '..' not in raw.parts, 'unsafe evidence path')
        path = root
        for part in raw.parts:
            path = path / part
            require(not path.is_symlink(), 'evidence link refused')
        require(path.resolve().is_relative_to(root) and path.is_file(), 'missing evidence')
        require(0 < path.stat().st_size <= 32 * 1024 * 1024, 'invalid evidence length')
        data = path.read_bytes()
        digest = sha(data)
        require(digest == row['sha256'] and digest not in cited, 'evidence digest incorrect or reused')
        cited.add(digest)
        if png:
            require(data.startswith(b'\x89PNG\r\n\x1a\n') and data[12:16] == b'IHDR' and
                    b'IEND' in data[-16:] and len(data) > 512, 'missing screenshot')
        else:
            text = data.decode('utf-8')
            require(all(str(t) in text for t in tokens), 'evidence does not match observed session')
        return digest

    evidence(doc, [cycle, link])
    cases = doc['cases']
    require(isinstance(cases,list) and len(cases)==3 and {c['name'] for c in cases}==set(ORDERS), 'three launch orders required')
    sessions = set()
    owners = {}
    snapshots = set()
    for case in cases:
        order = case['name']
        pair = [case[k] for k in ROLES]
        marks = [row['health'] for row in pair]
        server = marks[0]['pid']
        instance = marks[0]['instance']
        owners[order] = instance
        require(integer(server,2) and hexadecimal(instance,32), order+' invalid owner')
        apps = set()
        pids = set()
        tokens = [instance,server]

        def verify_health(h, row, sources=None):
            require(h['protocol']==PROTOCOL and h['version']==VERSION and h['link_sha256']==link, order+' stale SDK')
            require(integer(h['pid'],2) and h['pid']==server and h['instance']==instance, order+' split owner')
            require(integer(h['client_pid'],2) and h['client_pid']==row['health']['client_pid'] and
                    h['session']==row['session'], order+' client changed')
            require(all(integer(h[k]) for k in ('active_sources','devices','consumers')) and
                    h['devices'] <= 1 and h['devices'] <= h['active_sources'] <= h['consumers'] <= 2, order+' invalid counters')
            if sources is not None:
                require((h['devices'],h['active_sources'],h['consumers'])==(1,sources,2), order+' no simultaneous sources')

        for role,row in zip(ROLES,pair):
            require(integer(row['start_ns'],1) and integer(row['ready_ns'],1) and row['start_ns']<row['ready_ns'],order+' invalid '+role+' timestamps')
            require(hexadecimal(row['session'],32) and row['session'] not in sessions and row['session']!=instance, order+' session reused')
            sessions.add(row['session'])
            require(isinstance(row['app'],str) and re.fullmatch(APP,row['app']), order+' missing exact package key')
            apps.add(row['app'].split('/')[0])
            require(hexadecimal(row['install_before']) and row['install_before']==row['install_after'] and
                    integer(row['installs']) and row['installs']==0,order+' installation changed')
            snapshots.add(row['install_before'])
            verify_health(row['health'],row)
            pids.add(row['health']['client_pid'])
            tokens += [row['session'],row['health']['client_pid']]
        require(len(pids)==2 and server not in pids and len(apps)==2, order+' not separate clients/apps')
        wave,skill = pair
        if order=='cold_race':
            require(max(row['start_ns'] for row in pair) < min(row['ready_ns'] for row in pair), 'serialized race')
        else:
            first,second = pair if order=='wave_first' else pair[::-1]
            require(first['ready_ns'] <= second['start_ns'],order+' first client not ready')
        for field,expected in [('same',1),('different',2)]:
            require(isinstance(case[field],list) and len(case[field])==2,order+' missing paired health')
            for row,health in zip(pair,case[field]):
                verify_health(health,row,expected)
        evidence(case,tokens)
    require(len(snapshots)==1, 'multiple installations')
    require(owners['cold_race'] not in [owners[k] for k in ORDERS[:2]], 'cold race reused a live owner')
    require(not sessions.intersection(owners.values()),'instance used as a session')
    failures = [k for k in CHECKS if doc['checks'].get(k) is not True]
    require(not failures,'missing or failed controls: '+','.join(failures))

    if not integration:
        # Hardware and OS claims are scoped to one run. Cross-platform coverage
        # remains the job of the surrounding release gate.
        native=doc['native']
        require(native['clean_start'] is True and native['operator_independent'] is True, 'native onboarding not independent')
        require(native['python_installs']==0 and integer(native['python_installs']) and
                integer(native['repeat_runtime_installs']) and native['repeat_runtime_installs']==0,'duplicate dependency')
        for role in ROLES:
            receipt=native[role]
            require(receipt['entry']=='GUI' and receipt['cycle']==cycle and receipt['manifest_sha256']==manifest,'native receipt mismatch')
            evidence(receipt,[cycle,manifest,role,doc['platform'],doc['source']])
            evidence(receipt['screenshot'],[],png=True)
        for k in CHECKS+UX:
            detail=native['proofs'][k]
            require(detail['result']=='PASS', 'native failure: '+k)
            evidence(detail,[cycle,manifest,k])
        # Require observed outcomes as well as references to the raw records.
        p=native['proofs']
        for role in ROLES:
            consent=p[role+'_consent']
            revoke=p[role+'_revoke']
            require(consent['denied_before'] is True and integer(consent['explicit_actions']) and
                    consent['explicit_actions']==1 and integer(consent['events_after'],1),'invalid consent')
            require(revoke['denied_after'] is True and integer(revoke['other_events_after'],1),'revoke isolation failed')
        for key in ('invalid_api_denied','forgery_denied','replay_denied'):
            require(p[key]['denied'] is True and integer(p[key]['leaked_events']) and p[key]['leaked_events']==0,'unsafe access')
        require(all(p['cross_read_denied'][k] is True for k in ('wave_denied','skill_denied')),'one-way isolation')
        for key in ('clean_exit_survived','crash_survived'):
            for role in ROLES:
                survivor=p[key][role]
                require(survivor['same_owner'] is True and survivor['same_session'] is True and
                        integer(survivor['events_after'],1),'unproven survivor')
        restart=p['idle_rejoin']
        require(restart['old_instance'] in owners.values() and hexadecimal(restart['new_instance'],32) and
                restart['new_instance']!=restart['old_instance'] and restart['old_exited'] is True and
                restart['both_joined'] is True,'idle restart not established')
        require(p['no_reinstall']['before']==p['no_reinstall']['after']==next(iter(snapshots)),'inventory drift')
        for key in ('missing_guidance','incompatible_guidance'):
            require(p[key]['action_visible'] is True and p[key]['existing_preserved'] is True and
                    p[key]['automatic_install'] is False,'unsafe dependency fallback')
        if doc['source']=='physical':
            require(native['device_consent'] is True and native['mapping_confirmed'] is True and native['hardware_tested'] is True,'no physical consent or measurement')
            evidence(native['hardware'],[cycle,manifest,'physical'])
        else:
            require(native['hardware_tested'] is False and native['virtual_label_visible'] is True,'virtual scope not disclosed')
    return dict(status='SOFTWARE_EVIDENCE_ONLY' if integration else 'ELIGIBLE_FOR_INDEPENDENT_P0_REVIEW',
                platform=doc['platform'],source=doc['source'],cycle=cycle,evidence_files=len(cited),
                q09_pass=False,release_approved=False)


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('report',type=Path)
    for key in ('manifest-sha256','link-sha256','cycle'):
        ap.add_argument('--'+key,required=True)
    ap.add_argument('--integration-only',action='store_true')
    a=ap.parse_args()
    try:
        require(a.report.stat().st_size<=4*1024*1024,'oversized report')
        out=evaluate(parse(a.report.read_bytes()),a.report.parent,a.manifest_sha256,a.link_sha256,a.cycle,a.integration_only)
    except (ValueError,OSError,KeyError,TypeError,AttributeError,RecursionError,OverflowError) as exc:
        reason=str(exc) if isinstance(exc,Blocked) else 'invalid/missing evidence: '+type(exc).__name__
        print(json.dumps(dict(status='BLOCKED',reason=reason,q09_pass=False,release_approved=False)))
        return 1
    print(json.dumps(out))
    return 0


if __name__=='__main__':
    sys.exit(main())
