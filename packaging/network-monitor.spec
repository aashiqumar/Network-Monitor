Name:           network-monitor
Version:        1.0.0
Release:        1%{?dist}
Summary:        Real-time per-process network monitor

License:        MIT
URL:            https://github.com/user/network-monitor
Source0:        %{name}-%{version}.tar.gz

BuildArch:      noarch
Requires:       python3
Requires:       python3-psutil

%description
A Python script to monitor network usage per process on Fedora.
It distinguishes between isolated (namespaced) and shared (host) network usage.

%prep
%setup -q

%build
# Nothing to build for a pure Python script

%install
mkdir -p %{buildroot}/%{_bindir}
install -m 755 network-monitor %{buildroot}/%{_bindir}/network-monitor

%files
%{_bindir}/network-monitor

%changelog
* Tue Dec 02 2025 User <user@example.com> - 1.0.0-1
- Initial package
