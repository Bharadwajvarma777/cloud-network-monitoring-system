# Cloud Network Monitoring and Management System Using Python

Academic project for the EduSkills Juniper Networking Cloud Virtual Internship (Cohort 17).

## Overview

The system monitors authorised IP endpoints from your computer. It records availability and successful connection latency, displays the latest status and recent history, and exports CSV reports. It is a **local academic prototype**, not an official Juniper product or a deployed cloud service.

## Features

- Add/remove up to 20 IPv4/IPv6 endpoint records.
- Live TCP service connectivity checks and optional ICMP ping.
- Online, Offline and Unknown status with success latency in milliseconds.
- Manual checks, optional browser-driven 30-second checks, SQLite persistence.
- Latest 100 results on screen; CSV export of up to the most recent 100,000 observations.
- No third-party Python packages; no internet connection needed for the loopback demo.

## Requirements

Python 3.10 or newer, a web browser and a terminal (VS Code is optional). ICMP requires the operating system's ping utility and suitable permissions. Use TCP if ping is unavailable.

## Run the project

1. Extract the ZIP and open the folder containing `monitor.py` in VS Code.
2. Open Terminal > New Terminal.
3. On Windows, run:

   ```powershell
   py -3 monitor.py
   ```

   On macOS/Linux:

   ```bash
   python3 monitor.py
   ```

4. Open http://127.0.0.1:8000 in your browser.
5. Click **Run checks**. The local dashboard endpoint should be Online. The standby port (65530) should be Offline if no service is listening there.
6. Optionally check Auto-check every 30s while the page remains open. Click Export CSV to download results.
7. Press Ctrl+C in the terminal to stop.

If port 8000 is occupied, run `python monitor.py --port 8080 --db demo8080.db` (or replace python with py -3/python3). Open http://127.0.0.1:8080. A separate database ensures the initial dashboard target uses the new port. The first run seeds two local endpoints whenever inventory is empty. Data lives in monitor.db by default. Removing a device deletes its check history. Use a separate database for evaluation if desired.

## Add an authorised lab target

Enter a name, literal IP address, method and port (TCP only). Click Add endpoint and Run checks. For a Junos lab router with administrator permission, TCP 22 can test SSH reachability, or ICMP can test echo response when allowed. These checks do not log in, read configuration or change the router.

## Architecture

```
Browser (HTML / CSS / JS)
         | HTTP / JSON
Python ThreadingHTTPServer ---- SQLite (devices, checks)
         | up to five concurrent probes
TCP socket or system ping ---- Authorised endpoint
```

The browser fetches /api/state, adds targets through /api/devices, initiates /api/check, removes targets through /api/remove and downloads /api/report. The server binds only to loopback. State-changing requests require an ephemeral request token. This is a single-operator local demonstration, not a multi-user production system.

## Meaning of results

- Online: TCP connection established or confirmed ICMP echo response. TCP latency measures connection setup; ICMP latency comes from ping output.
- Offline: the connection or echo attempt did not succeed. A firewall, closed port or timeout can cause this even when the machine is running.
- Unknown: not checked yet, or ping unavailable/unconfirmed. No latency is stored for failed or unknown probes.

## Actual test evidence

Ran eight automated unit/integration tests successfully on Linux (Python 3.12). A separate live HTTP-triggered run of the localhost monitor on port 8000 produced:

| Endpoint | Status | Latency | Detail |
|---|---|---:|---|
| Local dashboard, 127.0.0.1:8000 | Online | 0.51 ms | TCP connection established |
| Local standby service, 127.0.0.1:65530 | Offline | — | Connection refused |

These are actual single-run loopback results recorded in UTC on 2026-12-22, not a claim about a Juniper router or cloud network. Your measured latency/status may differ. Browser automation could not launch in the execution environment; the HTTP endpoints were tested, but visual/browser interaction remains to be verified by opening the app locally. Live ICMP replies were not tested because ping was unavailable; the unavailable-ping branch was tested with a mock.

See `evidence/test-results.txt`, `evidence/live-results.json` and `evidence/live-report.csv`. To reproduce:

```bash
python -m unittest discover -s tests -v
```

## Repository structure

```
monitor.py             Backend, database, API, probes
static/                Dashboard UI
tests/test_monitor.py   Automated tests
evidence/              Actual test output and live run results
docs/                  Project report and viva guide
requirements.txt       No external dependencies
README.md              Setup and explanation
.gitignore             Excludes runtime database and cache files
```

## Upload to GitHub

1. Sign in to GitHub and create an empty repository named `cloud-network-monitor`. Choose public or private according to college policy. Do not initialise with a README when uploading via Git below.
2. Open the extracted project folder in the terminal and run:

```bash
git init
git add .
git commit -m "Initial cloud network monitoring project"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/cloud-network-monitor.git
git push -u origin main
```

Replace YOUR-USERNAME with your GitHub username. Authenticate using GitHub's supported login flow. Alternatively use GitHub's Add file > Upload files to upload the extracted files and folders (not the ZIP itself). Verify README renders, then share the repository URL with the faculty.

## Limitations and future scope

This system does not discover devices automatically, configure Junos devices, provide authentication for multiple users, deploy to a cloud platform or continuously monitor while the browser is closed. It uses one probe per observation, so it does not estimate packet loss or SLA uptime. In a future authorised lab, integrate SNMP/NETCONF telemetry, add scheduled server-side monitoring, authentication, TLS, alerting and access controls. Do not expose the local prototype to the internet or probe systems without permission.
