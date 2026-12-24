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
    Build --> Poll["Show run status and estimated elapsed progress"]
    Poll --> Done{"Successful run?"}
    Done -->|No| Logs["Show failure or cancellation and link to the run"]
    Done -->|Yes| Wait["Wait for this run and attempt"]
    Artifact --> Direct["Retrieve exact archive with owner authorization"]
    Wait --> Direct
    Direct -->|Available| Verify["Verify ZIP, binary hashes and profile"]
    Direct -->|Redirect blocked| Index
    Artifact --> Publish{"Successful owner build on main?"}
    Publish -->|Yes| Pages["Pages checks digests and allowed archive files"]
    Pages --> Index["Publish up to ten verified ZIPs and a JSON index"]
    Index --> Choose["Select a ready build by run and attempt"]
    Choose --> Verify
    Zip["Open trusted local ZIP"] --> Verify
    Verify --> Available{"Serial monitor disconnected?"}
    Available -->|No| Stop["Disconnect monitor and release port"]
    Stop --> Available
    Available -->|Yes| Confirm{"USB write confirmed?"}
    Confirm -->|Yes| Detect["Identify chip and read JEDEC flash ID"]
    Detect -->|ESP8266| Length["Read 24 bits using the SPI_USR1 length field"]
    Detect -->|Other targets| Size{"Flash capacity detected?"}
    Length --> Size
    Size -->|No| Abort["Stop before writing and release the port"]
    Size -->|Yes| Match{"Chip, cores and flash size compatible?"}
    Match -->|No| Abort
    Match -->|Yes| Flash["Write and verify factory image on ESP32 or tasmota.bin on ESP8266"]
    Confirm -->|Already installed| Local
    Flash --> Local{"User requested local settings and board replied to handshake?"}
    Page["Open builder without a firmware selection"] --> Monitor["Open serial monitor"]
    Flash --> Monitor
    Monitor --> Connect["Choose speed and explicitly select a port"]
    Connect --> Reader["Acquire read-only stream and lock flashing and setup"]
    Reader --> Display["Decode UTF-8 and show bounded local log"]
    Display -->|Pause| Buffer["Continue reading with the display frozen"]
    Buffer -->|Resume| Display
    Display -->|Save| File["Download visible text locally"]
    Reader -->|Stop or unplug| Unlock["Release reader, close port and unlock USB actions"]
    Local -->|Yes| USB["Send Wi-Fi or MQTT over USB only and wait for acknowledgement"]
    Local -->|No| End["Finish without transmitting credentials"]
```

New profiles start with the working base. The override disables the stock driver bundle and resets unselected feature defaults. Schema 1 profiles preserve the original upstream defaults.
