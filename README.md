# 📊 Fedora Network Monitor

![Python](https://img.shields.io/badge/Python-3.6%2B-blue)
![License](https://img.shields.io/badge/License-MIT-green)
![Platform](https://img.shields.io/badge/Platform-Fedora%20Linux-blue)

A lightweight, real-time terminal dashboard for monitoring per-process network usage on Fedora Linux. 
**No root privileges required.**

---

## ✨ Features

*   **🚀 Real-Time Monitoring**: Updates every second with live download/upload speeds.
*   **🔒 No Root Needed**: Works entirely in user space using standard Linux APIs.
*   **📦 Smart Detection**:
    *   **Isolated Apps**: Accurately tracks bandwidth for Flatpaks, containers, and namespaced apps.
    *   **Shared Apps**: Identifies active standard apps (Chrome, Firefox) and estimates activity based on connection counts.
*   **🧹 Clean Dashboard**:
    *   Groups helper processes (e.g., `jcef_helper` → `IntelliJ IDEA`).
    *   Filters out kernel threads and inactive noise.
    *   Sorts intelligently to show the most relevant apps first.
*   **📈 Session Totals**: Tracks total data usage for the running session.

## 📥 Installation

### Option 1: Fedora RPM (Recommended)

You can install it globally using the provided RPM package:

```bash
sudo dnf install ./network-monitor-1.0.0-1.fc42.noarch.rpm
```

### Option 2: Run from Source

1.  **Clone the repository**:
    ```bash
    git clone https://github.com/yourusername/network-monitor.git
    cd network-monitor
    ```

2.  **Install dependencies** (optional, for better process names):
    ```bash
    pip install psutil
    ```

3.  **Run the script**:
    ```bash
    python3 network_monitor.py
    ```

## 🖥️ Usage

Simply run the command in your terminal:

```bash
network-monitor
```

### Understanding the Output

| Column | Description |
| :--- | :--- |
| **Count** | Number of processes grouped under this application (e.g., Chrome tabs). |
| **Application** | Friendly name of the application. |
| **State** | **Isolated**: Running in a separate namespace (e.g., Flatpak). Stats are exact.<br>**Active**: Standard app with open connections. Stats are shared system totals. |
| **Download/Upload** | Current speed. `*` indicates the value is the System Total. |
| **Total Down/Up** | Total data used since the script started. |

> **Note on Shared Apps**: Standard Linux apps share the host network namespace. Without root, it is impossible to isolate their traffic. For these apps, the monitor displays the **System Total** bandwidth (marked with `*`) and sorts them by the number of active connections to help you identify the likely heavy users.

## 🛠️ Building the RPM

If you want to build the RPM yourself:

```bash
# 1. Install rpm-build
sudo dnf install rpm-build

# 2. Run the build command
rpmbuild --define "_topdir $(pwd)/rpmbuild" -ba packaging/network-monitor.spec
```

## 📄 License

This project is licensed under the MIT License.
