# Root Cause Reference Guide for Alarm Triaging

## Purpose
Provides examples and categories of typical root causes for alarms/anomalies in manufacturing operations. Reference when analyzing context for classification or proposing action plans.

## Primary Categories
- Electrical failures: Overload, short circuit, poor grounding
- Mechanical wear: Bearing failure, shaft misalignment, blockage
- Environmental issues: Temperature/humidity excursions, dust, airflow restriction
- Process faults: Out-of-spec material, programming error, unexpected input
- Human error: Incorrect config, maintenance left incomplete
- Network/IT issues: Data droppage, PLC loss, integration error

## Diagnostic Tips
- Correlate sensor data spikes with maintenance logs or operator inputs
- Review prior alarms on same asset for recurring patterns
- Use machine logs to validate timing of failures
- When in doubt, recommend first-level inspection and escalation if root cause remains unclear

## Quick Examples
| Alarm        | Common Root Causes        |
|-------------|--------------------------|
| Vibration   | Bearing wear, imbalance   |
| Overtemp    | Blocked cooling airflow   |
| Network     | PLC out-of-sync           |
| Pressure    | Supply blockage, valve    |
| Safety      | Door open, barrier bypass |

Reference this list to ensure proposals and decisions consider realistic manufacturing diagnostics.