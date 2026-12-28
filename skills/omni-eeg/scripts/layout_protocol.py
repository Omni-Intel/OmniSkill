"""Device-side contract adapter for the proposed Omni layout handshake."""
import secrets
import eeg_input


class LayoutError(ValueError):
    pass


def require_layout(ok):
    if not ok:
        raise LayoutError('设备通道表异常，请检查帽型或更新设备固件和 SDK')


def negotiate(board):
    read = getattr(board,'negotiate_layout',None)
    if read is None:
        return None  # Old SDK: no inferred positions.
    token=secrets.token_hex(16)
    offer=dict(op='HELLO',versions=[1],nonce=token)
    try:
        d=read(offer,timeout=3)
        require_layout(isinstance(d,dict) and d.get('schema')=='omni.layout.v1'
                       and d.get('nonce')==token and d.get('model')=='OmniBCI-8CH'
                       and d.get('unit')=='uV' and d.get('system')=='10-10'
                       and d.get('wiring') in ('fixed','identified')
                       and all(eeg_input.text(d.get(k)) for k in ('layout_id','reference','revision')))
        require_layout(type(d.get('hz')) is int and d['hz'] in (250,500,1000))
        cols=d.get('channels')
        require_layout(isinstance(cols,list) and len(cols)==8)
        sites={}
        for i,c in enumerate(cols,1):
            require_layout(isinstance(c,dict) and c.get('channel')=='CH'+str(i)
                           and 'site' in c and type(c.get('enabled')) is bool)
            if not c['enabled']:
                require_layout(c['site'] is None)
                continue
            site=c['site']
            require_layout(site in eeg_input.SITES and site not in sites)
            sites[site]=c['channel']
        require_layout(bool(sites))
        ack=dict(op='ACCEPT',nonce=token,layout_id=d['layout_id'],revision=d['revision'])
        require_layout(board.accept_layout(ack,timeout=3) is True)
        return dict(hz=d['hz'],layout_id=d['layout_id'],revision=d['revision'],
                    montage=dict(sites=sites,reference=d['reference'],evidence='fixed'))
    except LayoutError:
        raise
    except Exception as exc:
        raise LayoutError('通道表协商失败，请检查设备连接与版本') from exc
