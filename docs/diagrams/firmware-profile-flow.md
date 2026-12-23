# Tasmota catalog and firmware profiles

```mermaid
flowchart TD
    Source["Pinned Tasmota headers and feature table"] --> Scan["Read declarations, conditions and rules"]
    Scan --> Data["Catalog with reviewed metadata"]
    Data --> Export["Export catalog.json and report.json"]
    Options["Select board and preset or custom features"] --> Explain["Show why each extra flag is required"]
    Data --> Explain
    Explain --> Issue["Prefilled issue or board issue form"]
    Issue --> Owner{"Owner opened this issue and triggered this run?"}
    Owner -->|No| Ignore["Skip job"]
    Owner -->|Yes| Parse["Parse Markdown and expand feature dependencies"]
    Data --> Parse
    Parse --> Check{"Profile is canonical and passes header checks?"}
    Check -->|No| Reject["Fail with diagnostics"]
    Check -->|Yes| Header["Write user_config_override.h"]
    Explain --> Manual{"Owner dispatched and triggered this run?"}
    Manual -->|No| Ignore
    Manual -->|Yes| Allow{"Valid preset or allowed options?"}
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
    Artifact --> Verify["Verify ZIP, binary hashes and profile"]
    Zip["Open trusted local ZIP"] --> Verify
    Verify --> Confirm{"USB write confirmed?"}
    Confirm -->|Yes| Match{"Chip, cores and flash size compatible?"}
    Match -->|No| Reject
    Match -->|Yes| Flash["Write and verify factory image on ESP32 or tasmota.bin on ESP8266"]
    Confirm -->|Already installed| Local
    Flash --> Local{"User requested local settings and board replied to handshake?"}
    Local -->|Yes| USB["Send Wi-Fi or MQTT over USB only and wait for acknowledgement"]
    Local -->|No| End["Finish without transmitting credentials"]
```

New profiles start with the working base. The override disables the stock driver bundle and resets unselected feature defaults. Schema 1 profiles preserve the original upstream defaults.
