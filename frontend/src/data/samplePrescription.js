const SAMPLE_RX_SVG = `<svg xmlns="http://www.w3.org/2000/svg" width="900" height="620" viewBox="0 0 900 620">
  <rect width="900" height="620" fill="#FFFFFF"/>
  <rect x="24" y="24" width="852" height="572" rx="12" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="2"/>
  <rect x="24" y="24" width="852" height="82" rx="12" fill="#F0FDFA"/>
  <text x="54" y="64" font-family="Inter, Arial, sans-serif" font-size="24" font-weight="800" fill="#0F766E">CAREBRIDGE SAMPLE CLINIC (NON-PHI DEMO)</text>
  <text x="54" y="92" font-family="Inter, Arial, sans-serif" font-size="15" fill="#334155">Rx Outpatient Medication Sheet • Synthetic Verification Sample</text>
  <text x="54" y="152" font-family="Inter, Arial, sans-serif" font-size="30" font-weight="800" fill="#0F172A">℞</text>

  <text x="54" y="206" font-family="Inter, Arial, sans-serif" font-size="22" font-weight="600" fill="#0F172A">1. Tab. Paracetamol 500mg — 1 tab SOS (for fever/pain)</text>
  <text x="54" y="274" font-family="Inter, Arial, sans-serif" font-size="22" font-weight="600" fill="#0F172A">2. Tab. Pantoprazole 40mg — OD AC (Before Breakfast)</text>
  <text x="54" y="342" font-family="Inter, Arial, sans-serif" font-size="22" font-weight="600" fill="#0F172A">3. Tab. Ibuprofen 400mg — 1-0-1 PC (After Food, 5 days)</text>
  <text x="54" y="410" font-family="Inter, Arial, sans-serif" font-size="22" font-weight="600" fill="#0F172A">4. Tab. Aspirin 75mg — OD PC (After Food)</text>

  <g opacity="0.72">
    <text x="54" y="484" font-family="Georgia, serif" font-style="italic" font-size="23" fill="#475569">5. Tab. Celx... ??? mg — OD</text>
    <path d="M138 486 Q170 476 205 487 T275 482" fill="none" stroke="#64748B" stroke-width="2" stroke-dasharray="4 3"/>
  </g>

  <line x1="54" y1="534" x2="846" y2="534" stroke="#E2E8F0" stroke-width="1.5"/>
  <text x="54" y="566" font-family="Inter, Arial, sans-serif" font-size="14" fill="#64748B">Confirm unclear handwriting and drug interactions with your doctor or pharmacist.</text>
</svg>`;

export const SAMPLE_PRESCRIPTION_IMAGE_URL = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(
  SAMPLE_RX_SVG
)}`;

export const SAMPLE_OCR_OVERLAY_BOXES = [
  {
    id: 'line-1',
    status: 'verified',
    label: 'Paracetamol 500mg (0.97)',
    topPct: 29,
    leftPct: 5,
    widthPct: 76,
    heightPct: 7.5,
  },
  {
    id: 'line-2',
    status: 'verified',
    label: 'Pantoprazole 40mg (0.95)',
    topPct: 40,
    leftPct: 5,
    widthPct: 76,
    heightPct: 7.5,
  },
  {
    id: 'line-3',
    status: 'verified',
    label: 'Ibuprofen 400mg (0.94)',
    topPct: 51,
    leftPct: 5,
    widthPct: 79,
    heightPct: 7.5,
  },
  {
    id: 'line-4',
    status: 'verified',
    label: 'Aspirin 75mg (0.96)',
    topPct: 62,
    leftPct: 5,
    widthPct: 68,
    heightPct: 7.5,
  },
  {
    id: 'line-5',
    status: 'uncertain',
    label: 'Unclear handwriting (0.52) — Do Not Guess',
    topPct: 73.5,
    leftPct: 5,
    widthPct: 56,
    heightPct: 8.5,
  },
];

export const SAMPLE_TRIAGE_RESULT = {
  session_id: 'sample-demo-session',
  phi_file_deleted: true,
  generation_mode: 'offline_fallback_sample',
  safety_alerts: {
    interactions: [
      {
        medicine_1: 'Ibuprofen',
        medicine_2: 'Aspirin',
        generic_1: 'Ibuprofen',
        generic_2: 'Aspirin',
        severity: 'Moderate',
        explanation:
          'Ibuprofen can interfere with low-dose aspirin’s heart-protective effect and increases the risk of stomach irritation and gastrointestinal bleeding.',
        source_name: 'FDA Drug Interaction Advisory',
      },
    ],
    duplicate_ingredients: [],
    has_major_alerts: false,
  },
  uncertain_items_requiring_verification: [
    {
      raw_text: 'Tab. Celx... ??? mg — OD',
      candidate_medicine: 'Celx',
      possible_matches: [
        { name: 'Celexa (Citalopram)', score: 74 },
        { name: 'Celebrex (Celecoxib)', score: 70 },
      ],
      dosage: null,
      frequency: 'OD',
      frequency_plain_english: 'Once daily',
      confidence: 0.52,
      reasons: [
        'Low OCR confidence (< 0.70): unclear handwriting (0.52)',
        'Potential Look-Alike Sound-Alike (LASA) conflict: Celexa vs. Celebrex',
        'Missing dosage/strength (???)',
      ],
      action_required: 'Confirm exact medicine name and strength with your doctor or pharmacist.',
    },
  ],
  confirmed_medicines: [
    {
      medicine_name: 'Paracetamol',
      dosage: '500mg',
      frequency: 'SOS',
      frequency_plain_english: 'As needed (when required)',
      duration: null,
      confidence: 0.97,
      raw_text: '1. Tab. Paracetamol 500mg — 1 tab SOS',
    },
    {
      medicine_name: 'Pantoprazole',
      dosage: '40mg',
      frequency: 'OD AC',
      frequency_plain_english: 'Once daily, Before meals',
      duration: null,
      confidence: 0.95,
      raw_text: '2. Tab. Pantoprazole 40mg — OD AC',
    },
    {
      medicine_name: 'Ibuprofen',
      dosage: '400mg',
      frequency: '1-0-1 PC',
      frequency_plain_english: '1 in the morning, 0 in the afternoon, 1 at night (twice daily), After meals',
      duration: '5 days',
      confidence: 0.94,
      raw_text: '3. Tab. Ibuprofen 400mg — 1-0-1 PC for 5 days',
    },
    {
      medicine_name: 'Aspirin',
      dosage: '75mg',
      frequency: 'OD PC',
      frequency_plain_english: 'Once daily, After meals',
      duration: null,
      confidence: 0.96,
      raw_text: '4. Tab. Aspirin 75mg — OD PC',
    },
  ],
  rag_references: [
    {
      medicine_name: 'Paracetamol',
      generic_name: 'Paracetamol (Acetaminophen)',
      brand_names: ['Tylenol', 'Crocin', 'Dolo'],
      prescribed_dosage: '500mg',
      prescribed_schedule: 'As needed (when required)',
      documented_uses: 'Analgesic and antipyretic commonly used for fever reduction and mild-to-moderate pain relief.',
      standard_instructions: 'Take only as needed and check other cold/pain products to avoid doubling acetaminophen.',
      key_warnings: 'Exceeding maximum daily limits can cause liver injury.',
      source_name: 'MedlinePlus / NHS Medicines A-Z',
    },
    {
      medicine_name: 'Pantoprazole',
      generic_name: 'Pantoprazole',
      brand_names: ['Protonix', 'Pantocid', 'Pan'],
      prescribed_dosage: '40mg',
      prescribed_schedule: 'Once daily, Before meals',
      documented_uses: 'Proton pump inhibitor (PPI) that lowers stomach acid to protect the stomach lining and relieve reflux.',
      standard_instructions: 'Best taken once daily 30–60 minutes before breakfast.',
      key_warnings: 'Seek care for persistent stomach pain or black/tarry stools.',
      source_name: 'MedlinePlus / FDA DailyMed',
    },
    {
      medicine_name: 'Ibuprofen',
      generic_name: 'Ibuprofen',
      brand_names: ['Advil', 'Motrin', 'Brufen'],
      prescribed_dosage: '400mg',
      prescribed_schedule: '1 in the morning, 0 in the afternoon, 1 at night (twice daily), After meals',
      documented_uses: 'Nonsteroidal anti-inflammatory drug (NSAID) used to reduce inflammation, swelling, and pain.',
      standard_instructions: 'Take after food or with milk to minimize stomach irritation.',
      key_warnings: 'Can irritate the stomach and interact with aspirin; avoid exceeding prescribed duration.',
      source_name: 'FDA DailyMed / MedlinePlus',
    },
    {
      medicine_name: 'Aspirin',
      generic_name: 'Aspirin',
      brand_names: ['Ecosprin', 'Disprin'],
      prescribed_dosage: '75mg',
      prescribed_schedule: 'Once daily, After meals',
      documented_uses: 'Low-dose antiplatelet medicine commonly used to help prevent blood clots.',
      standard_instructions: 'Take once daily after food; swallow enteric-coated tablets whole.',
      key_warnings: 'Increases bleeding risk, especially when combined with NSAIDs like ibuprofen.',
      source_name: 'MedlinePlus / FDA DailyMed',
    },
  ],
  disclaimer:
    'Informational support only — CAREBRIDGE AI explains existing prescriptions and does not diagnose, prescribe, or replace your doctor or pharmacist.',
};
