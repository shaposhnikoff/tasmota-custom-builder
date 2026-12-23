# Tasmota catalog and firmware profiles

```mermaid
flowchart TD
    Source["Pinned Tasmota headers and feature table"] --> Scan["Read declarations, conditions and rules"]
    Scan --> Data["Catalog with reviewed metadata"]
    Data --> Export["Export catalog.json and report.json"]
    Issue["ESP32 or ESP8266 Issue Form"] --> Owner{"Owner opened this issue?"}
    Owner -->|No| Ignore["Skip job"]
    Owner -->|Yes| Parse["Parse Markdown and expand feature dependencies"]
    Data --> Parse
    Parse --> Validate{"Profile passes validation and host header checks?"}
    Validate -->|No| Reject["Fail with diagnostics"]
    Validate -->|Yes| Check{"Profile is canonical and passes header checks?"}
    Check -->|No| Reject
    Check -->|Yes| Header["Write user_config_override.h"]
    Manual["Owner chooses board and preset or custom features"] --> Allow{"Valid preset or allowed options?"}
    Allow -->|No| Reject
    Allow -->|Yes| Profile["Resolve base, extras and dependencies"]
    Data --> Profile
    Profile --> Save{"Named profile?"}
    Save -->|Yes| Commit["Save public JSON on a new branch and read that commit"]
    Commit --> Check
    Save -->|No| Check
    Header --> Patch["Add local USB setup before serial command logging"]
    Patch --> Build["Compile pinned Tasmota in the GHCR builder"]
    Build --> Artifact["Upload firmware, checksums, JSON and override"]
    Artifact --> Verify["Verify archive, binary hashes and board"]
    Verify --> Confirm{"USB write confirmed?"}
    Confirm -->|Yes| Flash["Write factory image on ESP32 or tasmota.bin on ESP8266"]
    Flash --> Local{"User requested local settings and board replied to handshake?"}
    Local -->|Yes| USB["Send Wi-Fi or MQTT over USB only and wait for acknowledgement"]
    Local -->|No| End["Finish without transmitting credentials"]
```

New profiles start with the working base. The override disables the stock driver bundle and resets unselected feature defaults. Schema 1 profiles preserve the original upstream defaults.
