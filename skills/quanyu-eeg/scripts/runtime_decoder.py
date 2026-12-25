"""Local decoder boundary. A model must declare a version and may abstain."""
import math


def decode(provider, frame):
    if provider is None or frame['abstain']:
        return dict(model=None, state=None, probability=None, confidence=None,
                    model_abstain=True, model_reason='unavailable' if provider is None else 'signal')
    try:
        output = provider.predict(frame)
        if output is None:
            return dict(model=provider.version,state=None, probability=None,confidence=None,
                        model_abstain=True,model_reason='rejected')
        p,c = output['probability'],output['confidence']
        if (not all(type(x) in (int,float) and math.isfinite(x) and 0<=x<=1 for x in [p,c])
                or not all(isinstance(x,str) and 0<len(x)<=100 for x in (provider.version,output['state']))):
            raise ValueError('Invalid decoder result')
        return dict(model=provider.version, state=output['state'], probability=p,
                    confidence=c, model_abstain=False, model_reason='ready')
    except Exception:
        return dict(model=None,state=None,probability=None,confidence=None,
                    model_abstain=True,model_reason='decoder_error')
