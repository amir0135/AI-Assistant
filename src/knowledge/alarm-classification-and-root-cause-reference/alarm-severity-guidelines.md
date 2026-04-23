# Alarm Severity Classification Guidelines

## Overview
This document outlines criteria for assigning severity levels to alarms and anomalies in manufacturing environments. Use these guidelines to classify alarms during AI analysis and human review.

## Severity Levels
- **Critical**: Immediate risk to safety, asset, or production. Requires urgent intervention.
- **High**: Severe operational impact, production at risk, quality or compliance event. Prompt action needed, but not emergency level.
- **Medium**: Reduced performance or minor quality risks. Action necessary within scheduled maintenance or after risk assessment.
- **Low**: Non-critical, informational, or predictive alerts. Monitor or address during routine processes.

## Examples
- **Critical**: Fire hazard detected, unauthorized access, hazardous material leak, full asset outage.
- **High**: Repeated overheat, excessive vibration, failed critical component, production bottleneck.
- **Medium**: Sensor drift, intermittent connectivity, degraded throughput.
- **Low**: Routine maintenance due, parameter warning outside optimal range.

## Decision Matrix
| Alarm Type                | Threshold Example  | Severity     |
|--------------------------|--------------------|--------------|
| Temperature Overheat     | >90°C (critical),  | Critical     |
|                          | 80–89°C (high)    | High         |
|                          | 70–79°C (medium)  | Medium       |
| Network Disruption       | >10 min outage     | Critical     |
|                          | <10 min            | Medium       |
| Unauthorized Access      | External badge scan| Critical     |
| Component Failure        | Production stopped | Critical     |
| Sensor Drift             | Readings >±10%    | Medium/Low   |

See attached tables (Appendix A) for more detailed thresholds per asset type.