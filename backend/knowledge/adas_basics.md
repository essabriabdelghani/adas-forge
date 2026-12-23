# Starter notes (paraphrased, to be verified against the actual standards)

ISO 26262 defines Automotive Safety Integrity Levels: QM (no safety requirement) and ASIL A to D, D being the most stringent. The level comes from the hazard analysis and risk assessment (HARA), which combines severity, exposure and controllability of a hazardous event.

An AEB function has two opposite failure modes that both belong in the hazard analysis: missing a real obstacle (no braking) and braking without a real obstacle (false activation), which can cause a rear-end collision. Good requirement sets cover both.

Requirements for an AEB function should be measurable: detection range, end-to-end latency, brake request threshold expressed as time-to-collision, achievable deceleration, actuation delay and the speed range in which the function operates.

ISO 21448 (SOTIF) addresses hazards that come from functional insufficiencies even when nothing is broken, for example camera performance in glare or radar limits on stationary targets. Requirements should state the operating design domain and the known limitations of sensors.

UN Regulation No. 152 covers advanced emergency braking systems for light vehicles, and Euro NCAP AEB protocols use car-to-car rear stationary, rear moving and rear braking scenarios as well as vulnerable road user scenarios. They are useful references when designing simulation scenarios.

Writing rules: one normative "shall" per requirement, no vague words such as fast or adequate, always include a number with its unit, link every requirement to the block that satisfies it and give a verification method (test, simulation, analysis or inspection).

A typical AEB chain is radar and/or camera, then sensor fusion, then the AEB controller, then the brake system, with a driver warning before the braking request and a driver override path.
