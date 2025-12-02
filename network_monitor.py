#!/usr/bin/env python3
"""
Fedora Network Monitor
----------------------
A real-time terminal dashboard for monitoring per-process network usage.
Works on Fedora 39+ with standard user permissions.

Features:
- Auto-detects if psutil is available, falls back to /proc parsing if not.
- Distinguishes between processes with isolated network namespaces (e.g., Flatpaks)
  and those sharing the host network.
- Shows Upload/Download speeds and Total usage.
- Sorts by current download speed.

Usage:
    python3 network_monitor.py
"""

import os
import sys
import time
import re
import argparse
from typing import Dict, List, Tuple, Optional

# Try to import psutil, but don't fail if missing
try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False

# --- Constants ---
REFRESH_RATE = 1.0  # Seconds
# ANSI Colors
C_RESET = "\033[0m"
C_HEADER = "\033[1;37;44m"  # White on Blue
C_GREEN = "\033[32m"
C_YELLOW = "\033[33m"
C_RED = "\033[31m"
C_CYAN = "\033[36m"
C_BOLD = "\033[1m"

def format_bytes(size: float) -> str:
    """Format bytes into human readable string."""
    power = 2**10
    n = 0
    power_labels = {0: 'B', 1: 'KB', 2: 'MB', 3: 'GB', 4: 'TB'}
    while size > power:
        size /= power
        n += 1
    return f"{size:.1f} {power_labels.get(n, 'TB')}"

def format_speed(size: float) -> str:
    """Format bytes per second."""
    return f"{format_bytes(size)}/s"

class ProcessInfo:
    """Data class for process information."""
    def __init__(self, pid: int, name: str, is_namespaced: bool, is_kernel: bool):
        self.pid = pid
        self.name = name
        self.is_namespaced = is_namespaced
        self.is_kernel = is_kernel
        self.has_connection = False
        self.rx_total = 0
        self.tx_total = 0
        self.rx_speed = 0.0
        self.tx_speed = 0.0
        self.last_rx = 0
        self.last_tx = 0
        self.last_check_time = 0.0

class SystemScanner:
    """Abstracts system information gathering (psutil vs /proc)."""
    
    def __init__(self):
        self.global_net_dev = self._read_file('/proc/net/dev')

    def _read_file(self, path: str) -> str:
        try:
            with open(path, 'r') as f:
                return f.read()
        except (PermissionError, FileNotFoundError):
            return ""

    def get_pids(self) -> List[int]:
        """Return list of all running PIDs."""
        if HAS_PSUTIL:
            return psutil.pids()
        else:
            pids = []
            try:
                for name in os.listdir('/proc'):
                    if name.isdigit():
                        pids.append(int(name))
            except FileNotFoundError:
                pass
            return pids

    def get_process_info(self, pid: int) -> Tuple[str, bool]:
        """Get process name and kernel thread status."""
        name = "Unknown"
        is_kernel = False
        
        if HAS_PSUTIL:
            try:
                proc = psutil.Process(pid)
                name = proc.name()
                # Heuristic: Kernel threads usually have empty cmdline in psutil too, 
                # or we can check terminal, but cmdline is best.
                if not proc.cmdline():
                    is_kernel = True
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                pass
        else:
            # Fallback: Read /proc/pid/cmdline
            try:
                with open(f'/proc/{pid}/cmdline', 'r') as f:
                    cmdline_content = f.read()
                    cmdline = cmdline_content.split('\0')
                    if cmdline and cmdline[0]:
                        name = os.path.basename(cmdline[0])
                    else:
                        # Empty cmdline usually means kernel thread
                        is_kernel = True
                        # Try getting comm name for kernel thread
                        with open(f'/proc/{pid}/comm', 'r') as f:
                            name = f.read().strip()
            except:
                pass
                
        return name, is_kernel

    def get_net_dev_content(self, pid: int) -> Optional[str]:
        """Read /proc/pid/net/dev content."""
        return self._read_file(f'/proc/{pid}/net/dev')
    
    def get_active_pids_with_connections(self) -> set:
        """Return a set of PIDs that have active INET connections."""
        active_pids = set()
        if HAS_PSUTIL:
            try:
                # This might require root for ALL processes, but works for user's own processes
                connections = psutil.net_connections(kind='inet')
                for c in connections:
                    if c.pid:
                        active_pids.add(c.pid)
            except (psutil.AccessDenied, psutil.ZombieProcess):
                pass
        return active_pids

    def parse_net_dev(self, content: str) -> Tuple[int, int]:
        """Parse net/dev content to get total RX and TX bytes."""
        rx_bytes = 0
        tx_bytes = 0
        
        if not content:
            return 0, 0

        lines = content.splitlines()
        # Skip header lines (usually first 2)
        for line in lines:
            if ':' not in line:
                continue
            
            parts = line.split(':')
            if len(parts) < 2:
                continue
                
            # interface name is parts[0]
            # stats are in parts[1]
            stats = parts[1].split()
            if len(stats) >= 9: # We need at least up to tx_bytes (index 8 if 0-indexed? No, rx is 0, tx is 8)
                # /proc/net/dev format:
                # face |bytes    packets errs drop fifo frame compressed multicast|bytes    packets errs drop fifo colls carrier compressed
                #        0        1      2    3    4    5     6           7        8        9       ...
                try:
                    # Skip loopback interface 'lo' to avoid double counting local traffic
                    if parts[0].strip() == 'lo':
                        continue
                    rx_bytes += int(stats[0])
                    tx_bytes += int(stats[8])
                except (ValueError, IndexError):
                    pass
                    
        return rx_bytes, tx_bytes

class NetworkMonitor:
    def __init__(self):
        self.scanner = SystemScanner()
        self.processes: Dict[int, ProcessInfo] = {}
        self.global_net_content = self.scanner._read_file('/proc/net/dev')
        self.system_rx_speed = 0.0
        self.system_tx_speed = 0.0
        self.last_system_rx = 0
        self.last_system_tx = 0
        self.last_system_check = time.time()
        
        # Initialize system totals
        self.last_system_rx, self.last_system_tx = self.scanner.parse_net_dev(self.global_net_content)

    def update(self):
        current_time = time.time()
        
        # 1. Update System Totals
        self.global_net_content = self.scanner._read_file('/proc/net/dev')
        sys_rx, sys_tx = self.scanner.parse_net_dev(self.global_net_content)
        
        time_delta_sys = current_time - self.last_system_check
        if time_delta_sys > 0:
            rx_diff = sys_rx - self.last_system_rx
            tx_diff = sys_tx - self.last_system_tx
            if rx_diff < 0: rx_diff = 0
            if tx_diff < 0: tx_diff = 0
            self.system_rx_speed = rx_diff / time_delta_sys
            self.system_tx_speed = tx_diff / time_delta_sys
            
        self.last_system_rx = sys_rx
        self.last_system_tx = sys_tx
        self.last_system_check = current_time

        # 2. Get Active Connections PIDs
        connected_pids = self.scanner.get_active_pids_with_connections()

        active_pids = set(self.scanner.get_pids())
        
        # Remove dead processes
        dead_pids = set(self.processes.keys()) - active_pids
        for pid in dead_pids:
            del self.processes[pid]
            
        # Update or add processes
        for pid in active_pids:
            net_content = self.scanner.get_net_dev_content(pid)
            
            # If we can't read net/dev (permission denied), skip
            if not net_content:
                continue
                
            # Check if namespaced
            is_namespaced = (net_content != self.global_net_content)
            
            rx, tx = self.scanner.parse_net_dev(net_content)
            
            if pid not in self.processes:
                name, is_kernel = self.scanner.get_process_info(pid)
                proc = ProcessInfo(pid, name, is_namespaced, is_kernel)
                proc.last_rx = rx
                proc.last_tx = tx
                proc.last_check_time = current_time
                self.processes[pid] = proc
            else:
                proc = self.processes[pid]
                time_delta = current_time - proc.last_check_time
                
                if time_delta > 0:
                    # Calculate speed
                    rx_diff = rx - proc.last_rx
                    tx_diff = tx - proc.last_tx
                    
                    # Handle counter wrap or reset
                    if rx_diff < 0: rx_diff = 0
                    if tx_diff < 0: tx_diff = 0
                    
                    proc.rx_speed = rx_diff / time_delta
                    proc.tx_speed = tx_diff / time_delta
                    
                    proc.rx_total += rx_diff
                    proc.tx_total += tx_diff
                    
                proc.last_rx = rx
                proc.last_tx = tx
                proc.last_check_time = current_time
            
            # Update connection status
            self.processes[pid].has_connection = (pid in connected_pids)

    def get_aggregated_apps(self):
        """Aggregate process stats by name."""
        apps = {}
        
        for p in self.processes.values():
            # FILTER: Skip kernel threads
            if p.is_kernel:
                continue
                
            # FILTER: Skip inactive processes
            is_active_traffic = (p.rx_speed > 0 or p.tx_speed > 0)
            is_relevant = p.has_connection or (p.is_namespaced and (is_active_traffic or p.rx_total > 0))
            
            if not is_relevant:
                continue

            if p.name not in apps:
                apps[p.name] = {
                    'name': p.name,
                    'count': 0,
                    'rx_speed': 0.0,
                    'tx_speed': 0.0,
                    'rx_total': 0,
                    'tx_total': 0,
                    'is_namespaced': False,
                    'has_connection': False
                }
            
            app = apps[p.name]
            app['count'] += 1
            app['rx_speed'] += p.rx_speed
            app['tx_speed'] += p.tx_speed
            app['rx_total'] += p.rx_total
            app['tx_total'] += p.tx_total
            
            # If any instance is namespaced, mark app as namespaced (priority)
            if p.is_namespaced:
                app['is_namespaced'] = True
            
            # If any instance has connection, mark app as having connection
            if p.has_connection:
                app['has_connection'] = True
                
        return list(apps.values())

    def display(self):
        # Clear screen using os.system for better compatibility
        os.system('clear')
        
        # Print System Total
        print(f"{C_HEADER} SYSTEM TOTAL: Download: {format_speed(self.system_rx_speed):<12} Upload: {format_speed(self.system_tx_speed):<12} {C_RESET}\n")
        
        print(f"{C_HEADER}{'Count':<6} {'Name':<25} {'State':<12} {'Download':<12} {'Upload':<12} {'Total Down':<12} {'Total Up':<12}{C_RESET}")
        
        # Get aggregated apps
        apps_list = self.get_aggregated_apps()
        
        # Sort logic:
        # 1. Total Download (Descending) - STABILITY
        # 2. Current Download Speed (Descending) - SECONDARY
        
        def sort_key(app):
            # Primary: Total Download
            # Secondary: Current Speed
            return (app['rx_total'], app['rx_speed'])

        apps_list.sort(key=sort_key, reverse=True)
        
        # Dynamic Height
        try:
            term_size = os.get_terminal_size()
            height = term_size.lines
            # Header takes ~4 lines, Footer takes ~2 lines
            max_rows = max(5, height - 7)
        except OSError:
            max_rows = 20
        
        count = 0
        for app in apps_list:
            if count >= max_rows: break
            
            if app['is_namespaced']:
                state_str = f"{C_GREEN}Isolated{C_RESET}"
                dl_str = format_speed(app['rx_speed'])
                ul_str = format_speed(app['tx_speed'])
                td_str = format_bytes(app['rx_total'])
                tu_str = format_bytes(app['tx_total'])
            else:
                if app['has_connection']:
                    state_str = f"{C_CYAN}Active{C_RESET}"
                    # Show System Total for Active Shared apps with a visual indicator
                    dl_str = f"{C_CYAN}* {format_speed(self.system_rx_speed)}{C_RESET}"
                    ul_str = f"{C_CYAN}* {format_speed(self.system_tx_speed)}{C_RESET}"
                else:
                    state_str = f"{C_YELLOW}Shared{C_RESET}"
                    dl_str = f"{C_YELLOW}---{C_RESET}"
                    ul_str = f"{C_YELLOW}---{C_RESET}"
                    
                td_str = f"{C_YELLOW}---{C_RESET}"
                tu_str = f"{C_YELLOW}---{C_RESET}"
            
            # Truncate name
            name = app['name'][:24]
            proc_count = app['count']
            
            print(f"{proc_count:<6} {name:<25} {state_str:<21} {dl_str:<21} {ul_str:<21} {td_str:<21} {tu_str:<12}")
            count += 1
            
        print("-" * 80)
        print(f"{C_CYAN}Info: 'Active' apps share system bandwidth (*). 'Isolated' apps show real stats.{C_RESET}")
        if not HAS_PSUTIL:
            pass

def main():
    parser = argparse.ArgumentParser(description="Fedora Network Monitor")
    parser.parse_args()
    
    monitor = NetworkMonitor()
    
    try:
        while True:
            monitor.update()
            monitor.display()
            time.sleep(REFRESH_RATE)
    except KeyboardInterrupt:
        print(f"\n{C_GREEN}Exiting...{C_RESET}")
        sys.exit(0)

if __name__ == "__main__":
    main()
