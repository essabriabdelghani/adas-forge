EXAMPLES = [
    {"id": "aeb-fusion", "title": "AEB — radar + camera fusion", "source": """flowchart LR
  RAD[Front Radar]:::sensor --> FUS[Sensor Fusion]:::controller
  CAM[Front Camera]:::sensor --> FUS
  FUS -->|object list| AEB[AEB Controller]:::controller
  AEB -->|warning| HMI[Driver Warning]:::hmi
  AEB -->|brake request| BRK[Brake Actuator]:::actuator
  DRV[Driver]:::actor -->|override| AEB
  classDef sensor fill:#dbeafe,stroke:#2456d6
  classDef controller fill:#e0e7ff,stroke:#4338ca
  classDef actuator fill:#fde68a,stroke:#b45309
  classDef hmi fill:#d1fae5,stroke:#047857
  classDef actor fill:#f1f5f9,stroke:#475569"""},
    {"id": "lka", "title": "Lane Keeping Assist", "source": """flowchart LR
  CAM[Lane Camera]:::sensor --> LKA[LKA Controller]:::controller
  HOD[Hands-on Detection]:::sensor -->|torque| LKA
  LKA -->|steering torque| EPS[Steering Actuator]:::actuator
  LKA -->|takeover request| HMI[Cluster Display]:::hmi"""},
    {"id": "broken", "title": "Incomplete model (judge demo)", "source": """flowchart LR
  CAM[Front Camera]:::sensor --> ECU[Vision ECU]:::controller
  BRK[Brake Actuator]:::actuator
  LID[Lidar]:::sensor"""},
]
