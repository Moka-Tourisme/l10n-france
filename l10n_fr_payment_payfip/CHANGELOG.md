# Changelog
All notable changes to this project will be documented in this file.

## [18.0.18.0.2] 2026-12-30
### Fixed
- Calls to the PayFIP web service now time out (5 s to connect, 15 s to read). Without a timeout, a PayFIP outage kept each payment attempt waiting about 130 s while the sale order stayed locked, which made the whole site unreachable.
- Network errors of any kind and non-XML answers from PayFIP are handled instead of raising an error page.
- When PayFIP gives no operation identifier, the customer is told the service is unavailable instead of being sent to PayFIP with an empty one.

## [18.0.18.0.1] 2026-10-29
### Removed
- The scheduled action "Check PayFIP Transaction Status", which asked PayFIP for the result of every unfinished transaction every 2 minutes. PayFIP notifies us (IPN and return of the customer).
- Unfinished transactions older than 48 hours are cancelled at update.

## [16.0.1] 2024-03-06
### Initialisation of the module.

