"""Ideaalne inverteeriv Schmitti triger. Sünteetiline, mitte LM358N SPICE."""
import json
import math


def thresholds(vref=1.65, rref=10_000., rfeedback=100_000., low=0., high=3.5):
    if (not all(math.isfinite(value) for value in (vref, rref, rfeedback, low, high))
            or min(rref, rfeedback) <= 0 or not low < vref < high):
        raise ValueError('Mudeli parameetrid')
    def level(output): return (vref*rfeedback+output*rref)/(rref+rfeedback)
    return level(low),level(high)


def simulate(values):
    lower,upper=thresholds()
    alarm=False; states=[]
    for v in values:
        if not math.isfinite(v):
            raise ValueError('Sisendpinge peab olema lõplik arv')
        if not alarm and v>=upper: alarm=True
        elif alarm and v<=lower: alarm=False
        states.append(alarm)
    return states


def main():
    lower,upper=thresholds()
    cases={'synthetic_normal':[1.2,1.35,1.55,1.65,1.3],
           'synthetic_high':[1.2,1.7,2.2,1.7,1.55,1.3],
           'synthetic_noise':[1.2]+[1.55,1.73]*20}
    print(json.dumps({'kind':'synthetic ideal simulation','lower_v':lower,'upper_v':upper,'hysteresis_v':upper-lower,
                      'states':{k:simulate(v) for k,v in cases.items()}},indent=2))

if __name__=='__main__': main()
