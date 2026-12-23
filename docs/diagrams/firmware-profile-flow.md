# Tasmota catalog and firmware profiles

```mermaid
flowchart TD
    Source["Pinned Tasmota headers and feature table"] --> Scan["Read declarations, conditions and rules"]
    Scan --> Data["Catalog with reviewed metadata"]
    Data --> Export["Export catalog.json and report.json"]
    Issue["ESP32 or ESP8266 Issue Form"] --> Owner{"Owner created and edited the issue?"}
    Owner -->|No| Ignore["Skip job"]
    Owner -->|Yes| Parse["Parse Markdown and expand feature dependencies"]
    Data --> Parse
    Parse --> Validate{"Profile passes validation and host header checks?"}
    Validate -->|No| Reject["Fail with diagnostics"]
    Validate -->|Yes| Review["Create or update a PR with one JSON profile"]
    Review --> Merge{"Owner merged this profile PR into main?"}
    Merge -->|No| Ignore
    Merge -->|Yes| Read["Read profile from merge commit"]
    Data --> Read
    Read --> Check{"Profile is canonical and passes header checks?"}
    Check -->|No| Reject
    Check -->|Yes| Header["Write user_config_override.h"]
    Manual["Owner chooses board and preset or custom features"] --> Allow{"Valid preset or allowed options?"}
    Allow -->|No| Reject
    Allow -->|Yes| Profile["Resolve base, extras and dependencies"]
    Data --> Profile
    Profile --> Check
    Header --> Build["Compile pinned Tasmota in the GHCR builder"]
    Build --> Artifact["Upload firmware, checksums, JSON and override"]
```

New profiles start with the working base. The override disables the stock driver bundle and resets unselected feature defaults. Schema 1 profiles preserve the original upstream defaults.
