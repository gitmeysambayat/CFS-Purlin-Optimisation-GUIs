/* Validation evidence for gui/validation. Source labels: DOC published value,
   DIG digitised from a published figure, FE own Abaqus run, EC3 cfsopt screening estimate.
   Test values: Nguyen et al. (2017), Thin-Walled Structures 118, 105-112 (Table 4).
   FE values: own Abaqus/Standard 2025 runs (9 Dec 2026). No published curves are redistributed. */
window.VALIDATION = {
  specimens: [
    {name: "Z-W170T1.6", role: "benchmark", test: 12.54, sd: 1.30, n: 4, fe: 12.17, ec3: 10.92},
    {name: "Z-W145T1.5", role: "independent check (not used to set up the model)", test: 9.50, sd: 0.10, n: 4, fe: 9.07, ec3: 7.63}
  ],
  sensitivity: {
    test_mean: 55.92, band: [50.1, 61.7], unit: "kN (peak jack load on the pair)",
    cases: [
      {name: "Baseline (5 mm mesh, braces at 400 mm, 0.94t)", P: 54.27, base: true},
      {name: "Imperfection 0.10t", P: 55.45},
      {name: "Braces also restrain flange twist", P: 55.24},
      {name: "Cold-worked corners", P: 54.37},
      {name: "Cleat 60 mm", P: 53.30},
      {name: "Mesh 10 mm", P: 53.01},
      {name: "Imperfection 1.55t", P: 52.67},
      {name: "Braces at about 900 mm", P: 51.02}
    ]
  },
  stiffness: [
    ["Initial stiffness 5-30 kN, test", "2.76 kN/mm", "DIG"],
    ["Initial stiffness 5-30 kN, FE baseline", "3.04 kN/mm (+10.3%)", "FE"],
    ["Elastic FE, baseline", "3.08 kN/mm", "FE"],
    ["Elastic FE, no braces", "2.87 kN/mm", "FE"],
    ["Elastic FE, small cleat patch", "3.04 kN/mm", "FE"],
    ["Displacement at peak, test / FE", "22.0 / 19.3 mm", "DIG / FE"]
  ],
  reproducibility: [
    ["PC (Abaqus 2025, 4 cores)", "54.2668 kN", "FE"],
    ["Hyperion2 HPC (Slurm job, 4 cores)", "54.2662 kN, same 106 increments", "FE"]
  ]
};
