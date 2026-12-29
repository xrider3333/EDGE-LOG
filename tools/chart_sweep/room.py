"""Is there room to begin a part? C: over 3 GB free and at least 4 GB of memory promises left (29 December 2026: Windows made the page file bigger until C: had 423 MB, while free memory looked fine)."""
import ctypes,os,shutil,time
class M(ctypes.Structure):_fields_=[('n',ctypes.c_ulong),('load',ctypes.c_ulong)]+[(k,ctypes.c_ulonglong) for k in('phys','availphys','limit','left','virt','availvirt','ext')]
class P(ctypes.Structure):_fields_=[('n',ctypes.c_ulong)]+[(k,ctypes.c_size_t) for k in('total','limit','peak','phys','avail','cache','kt','kp','kn','page')]+[(k,ctypes.c_ulong) for k in('h','pr','th')]
def left():   # of the whole PC: limit less what is promised, in GB
    p=P();p.n=ctypes.sizeof(P);assert ctypes.windll.psapi.GetPerformanceInfo(ctypes.byref(p),p.n);return (p.limit-p.total)*p.page/2**30
def disk():return shutil.disk_usage(os.environ.get('SystemDrive','C:')+'/').free/2**30
def ok():return disk()>3 and left()>=4
def say():return 'C: %.1f GB free, %.1f GB of memory promises left'%(disk(),left())
def wait(stop,tell=None):   # True = room, False = stopped
    t=0
    while not ok():
        if stop():return False
        if tell and t%20==0:tell('waits for room: '+say())
        t+=1;time.sleep(15)
    return True
if __name__=='__main__':print(ok(),say())
