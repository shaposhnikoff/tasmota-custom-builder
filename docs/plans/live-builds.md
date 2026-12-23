# Live firmware builds

Track the ready-to-flash work in #4. Keep builds owner-only and retain explicit USB confirmation.

- [x] Show progress on the builder for direct runs and owner issues. Identify each run and attempt independently.
- [x] Configure Pages to rebuild after successful owner builds on main. Publish at most ten verified firmware ZIPs and a data-only index. Keep deployment credentials out of the site.
- [x] Check the selected entry against the downloaded bytes. Retain manual ZIP import and board checks.
- [x] Test owner and fork filters, skipped and failed runs, retries, expired artifacts, mismatched bytes and a blocked download redirect.

The local Pages publisher retrieved run 51444766540. Its ZIP matched the original download byte for byte. Chrome tests used this archive with simulated run transitions for the public and direct paths. A production Pages deployment and end-to-end dispatch from the published UI require the owner to merge the change.
