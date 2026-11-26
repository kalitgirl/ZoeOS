"""Original v0.9.3 feature extraction; unchanged numerical pipeline."""
import io,wave,math
import numpy as np
from scipy.signal import resample_poly
from scipy.fft import dct
R=16000
freq=np.fft.rfftfreq(512,1/R)
mel=lambda h:2595*np.log10(1+h/700)
points=700*(10**(np.linspace(mel(80),mel(7600),42)/2595)-1)
FB=np.array([np.maximum(0,np.minimum((freq-a)/(b-a),(c-freq)/(c-b))) for a,b,c in zip(points,points[1:],points[2:])])
def pcm(data):
    with wave.open(io.BytesIO(data),'rb') as f:
        assert f.getnchannels()==1 and f.getsampwidth()==2
        rate=f.getframerate(); x=np.frombuffer(f.readframes(f.getnframes()),'<i2').astype(float)/32768
    g=math.gcd(rate,R)
    return resample_poly(x,R//g,rate//g) if rate!=R else x

def feature(x):
    x=np.asarray(x,float);x=x-x.mean()
    if len(x)<400:x=np.pad(x,(0,400-len(x)))
    frames=np.lib.stride_tricks.sliding_window_view(x,400)[::160]
    e=np.sqrt(np.mean(frames**2,axis=1));peak=max(e.max(),1e-8)
    ix=np.flatnonzero(e>max(.004,peak*.08))
    if not len(ix):return np.zeros(385)
    lo=max(0,ix[0]-2);hi=min(len(frames),ix[-1]+3)
    frames=frames[lo:hi];e=e[lo:hi]
    spec=abs(np.fft.rfft(frames*np.hanning(400),512))**2
    mf=dct(np.log(np.maximum(spec@FB.T,1e-10)),axis=1,norm='ortho')[:,1:13]
    matrix=np.column_stack((mf,np.log(np.maximum(e/peak,1e-5))))
    t=np.linspace(0,len(matrix)-1,29)
    out=np.array([np.interp(t,np.arange(len(matrix)),v) for v in matrix.T]).ravel()
    return np.r_[out,len(matrix)*.01,mf.std(axis=0)[:7]]
