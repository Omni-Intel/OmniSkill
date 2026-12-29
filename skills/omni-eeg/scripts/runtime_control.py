import eeg_input

POSTERIOR = dict(eeg_input.DEFAULT,mode='sites',regions=[dict(region='枕区',sites=['O1','O2'])],min_hz=250)
KINDS=('trigger','continuous','scan4')
TTL=450


def declaration(kind):
    if kind not in KINDS:
        raise ValueError('不支持的控制类型')
    return dict(schema='omni.control.v1',kind=kind,decoder='relative-alpha-v1',
                high=.72,low=.58,ttl_ms=TTL,permissions=['events'],calibration='session',
                evidence='untested',model=None,window_ms=1000,baseline_windows=20,
                metric='8–12 Hz / broadband AC',pause_on=['reject','unavailable','calibrating'],
                resume='fresh-window-and-release',score='source-separated-no-assist',
                output={'scan4':'selected-direction','trigger':'rising-edge','continuous':'value'}[kind])


