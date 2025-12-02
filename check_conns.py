import psutil
import os

def check_connections():
    print(f"My PID: {os.getpid()}")
    print(f"User: {os.getlogin()}")
    
    try:
        connections = psutil.net_connections(kind='inet')
        print(f"Total connections found: {len(connections)}")
        
        apps_with_conns = set()
        for c in connections:
            if c.pid:
                try:
                    p = psutil.Process(c.pid)
                    apps_with_conns.add(p.name())
                except:
                    pass
        
        print("Apps with connections:", apps_with_conns)
        
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    check_connections()
