import psutil
import os

def check_proc():
    my_pid = os.getpid()
    print(f"My PID: {my_pid}")
    
    # Read global net/dev
    with open('/proc/net/dev', 'r') as f:
        global_net = f.read()
    
    readable_io = 0
    readable_net = 0
    unique_net = 0
    total = 0
    
    for pid in psutil.pids():
        if pid == my_pid: continue
        total += 1
        
        # Check IO
        try:
            with open(f'/proc/{pid}/io', 'r') as f:
                f.read()
            readable_io += 1
        except PermissionError:
            pass
        except Exception:
            pass
            
        # Check Net
        try:
            with open(f'/proc/{pid}/net/dev', 'r') as f:
                proc_net = f.read()
            readable_net += 1
            if proc_net != global_net:
                unique_net += 1
        except PermissionError:
            pass
        except Exception:
            pass

    print(f"Total processes scanned: {total}")
    print(f"Readable /proc/pid/io: {readable_io}")
    print(f"Readable /proc/pid/net/dev: {readable_net}")
    print(f"Unique /proc/pid/net/dev: {unique_net}")

if __name__ == "__main__":
    check_proc()
