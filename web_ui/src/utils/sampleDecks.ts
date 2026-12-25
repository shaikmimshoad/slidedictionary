import { getLanguageByCode } from '../data/languages';
import type { DemoSlideContent, LanguageCode } from '../types';

export interface SampleDeck {
  id: string;
  title: string;
  courseCode: string;
  englishSlides: DemoSlideContent[];
}

export const SAMPLE_DECKS: Record<string, SampleDeck> = {
  'memory-hierarchy': {
    id: 'memory-hierarchy',
    title: 'Memory Hierarchy & Caching',
    courseCode: 'CS 101',
    englishSlides: [
      {
        kicker: 'Slide 01 · Computer Fundamentals',
        title: 'Memory Hierarchy & Caching',
        subtitle: 'Why modern processors balance speed, capacity, and cost across multiple storage layers.',
        diagramType: 'layers',
        diagramLabels: ['CPU Registers (~1 ns)', 'L1 / L2 / L3 Cache', 'Main Memory (RAM)', 'SSD / NVMe Storage'],
        footerNote: 'CS 101 · Dr. A. Rahman',
      },
      {
        kicker: 'Slide 02 · Core Principle',
        title: 'The Principle of Locality',
        bullets: [
          'Temporal locality: recently accessed instructions or data are likely to be requested again soon.',
          'Spatial locality: memory addresses close to a recently accessed item tend to be accessed next.',
          'Caches exploit both patterns to keep active working sets close to the CPU cores.',
        ],
        callout: 'Higher hit rate directly reduces average memory access time (AMAT).',
        footerNote: 'Chapter 4 · Locality',
      },
      {
        kicker: 'Slide 03 · Performance Math',
        title: 'Average Memory Access Time',
        formula: 'AMAT = Hit Time + (Miss Rate × Miss Penalty)',
        bullets: [
          'Hit Time: cycles needed to find and read a block from the cache.',
          'Miss Rate: fraction of memory requests that are not present in the cache.',
          'Miss Penalty: extra cycles required to fetch the block from RAM or lower cache.',
        ],
        diagramType: 'metrics',
        diagramLabels: ['L1 Hit: 4 cycles', 'RAM Access: 100 cycles', 'Target Hit Rate: 96%'],
        footerNote: 'Formula stays in English',
      },
      {
        kicker: 'Slide 04 · Mapping Strategies',
        title: 'Cache Mapping Comparison',
        diagramType: 'comparison',
        diagramLabels: ['Direct-Mapped', 'Set-Associative', 'Fully Associative'],
        bullets: [
          'Direct-mapped offers the fastest lookup with one fixed slot per block.',
          'Set-associative reduces conflict misses while keeping hardware cost balanced.',
          'Fully associative allows placement anywhere, maximizing hit rate at higher cost.',
        ],
        footerNote: 'Hardware design trade-off',
      },
      {
        kicker: 'Slide 05 · Write Policies',
        title: 'Keeping Cache and RAM Consistent',
        diagramType: 'flow',
        diagramLabels: ['CPU Write', 'Cache Line', 'RAM Update'],
        bullets: [
          'Write-through updates cache and main memory together for simpler consistency.',
          'Write-back marks modified lines as dirty and writes to RAM only on eviction.',
          'Dirty bits prevent unnecessary writes to unmodified cache lines.',
        ],
        footerNote: 'Coherence basics',
      },
      {
        kicker: 'Slide 06 · Summary',
        title: 'Key Takeaways for Exam Prep',
        bullets: [
          'Fast memory is small and expensive; large memory is slower and cheaper.',
          'Even a 2% reduction in miss rate can noticeably speed up CPU-bound programs.',
          'Remember the AMAT equation and when write-back beats write-through.',
        ],
        callout: 'Review Exercise: Calculate AMAT when hit time is 2 ns, miss rate is 5%, and miss penalty is 40 ns.',
        footerNote: 'End of Lecture 04',
      },
    ],
  },
  'searching-algorithms': {
    id: 'searching-algorithms',
    title: 'Searching & Time Complexity',
    courseCode: 'CS 101',
    englishSlides: [
      {
        kicker: 'Slide 01 · Algorithms',
        title: 'Searching & Time Complexity',
        subtitle: 'Comparing sequential inspection with divide-and-conquer search on sorted arrays.',
        diagramType: 'comparison',
        diagramLabels: ['Linear Search · O(n)', 'Binary Search · O(log n)'],
        footerNote: 'CS 101 · Lecture 05',
      },
      {
        kicker: 'Slide 02 · Sequential Scan',
        title: 'Linear Search',
        bullets: [
          'Checks elements one by one from index 0 until the target value is found.',
          'Works on both unsorted and sorted lists with zero preprocessing.',
          'Worst-case complexity grows linearly with input size: O(n).',
        ],
        callout: 'Best used for small lists or data searched only once.',
        footerNote: 'Sequential search',
      },
      {
        kicker: 'Slide 03 · Divide and Conquer',
        title: 'Binary Search',
        formula: 'mid = low + floor((high - low) / 2)',
        bullets: [
          'Requires the collection to be sorted in ascending or descending order.',
          'Discards half of the remaining search range on every comparison.',
          'For 1,000,000 sorted items, binary search needs at most 20 comparisons.',
        ],
        diagramType: 'flow',
        diagramLabels: ['Sorted Array', 'Compare Mid', 'Halve Range'],
        footerNote: 'Logarithmic scaling',
      },
      {
        kicker: 'Slide 04 · Practice Check',
        title: 'Choosing the Right Search',
        bullets: [
          'Use linear search when n is small or sorting would cost more than scanning.',
          'Use binary search when data is already sorted or queried repeatedly.',
          'For key-value lookups with dynamic inserts, consider a hash table.',
        ],
        footerNote: 'End of Lecture 05',
      },
    ],
  },
  'cellular-respiration': {
    id: 'cellular-respiration',
    title: 'Cellular Respiration Overview',
    courseCode: 'BIO 204',
    englishSlides: [
      {
        kicker: 'Slide 01 · Cellular Biology',
        title: 'Cellular Respiration Overview',
        subtitle: 'How living cells convert chemical energy in glucose into usable ATP molecules.',
        formula: 'C₆H₁₂O₆ + 6 O₂ → 6 CO₂ + 6 H₂O + ATP',
        footerNote: 'BIO 204 · Prof. M. Nair',
      },
      {
        kicker: 'Slide 02 · Stage 1',
        title: 'Glycolysis (Cytoplasm)',
        bullets: [
          'Splits one 6-carbon glucose molecule into two 3-carbon pyruvate molecules.',
          'Occurs in the cytoplasm and does not require oxygen.',
          'Yields a net gain of 2 ATP and 2 NADH per glucose molecule.',
        ],
        diagramType: 'flow',
        diagramLabels: ['Glucose (6C)', 'Enzyme Steps', '2 Pyruvate (3C)'],
        footerNote: 'Anaerobic stage',
      },
      {
        kicker: 'Slide 03 · Stage 2 & 3',
        title: 'Krebs Cycle & Electron Transport',
        bullets: [
          'Pyruvate enters mitochondria and drives the Citric Acid (Krebs) cycle.',
          'Electron carriers NADH and FADH₂ transfer high-energy electrons across the inner membrane.',
          'ATP synthase produces the majority of cellular ATP using the proton gradient.',
        ],
        diagramType: 'cycle',
        diagramLabels: ['Pyruvate', 'Krebs Cycle', 'NADH / FADH₂', 'ATP Synthase'],
        footerNote: 'Aerobic pathway',
      },
      {
        kicker: 'Slide 04 · Energy Yield',
        title: 'ATP Summary Across Stages',
        diagramType: 'metrics',
        diagramLabels: ['Glycolysis: 2 ATP', 'Krebs Cycle: 2 ATP', 'ETC: ~28–32 ATP'],
        callout: 'Aerobic respiration yields far more ATP per glucose than fermentation alone.',
        footerNote: 'End of Chapter 03',
      },
    ],
  },
};

interface LocalizedOverrides {
  titles: Record<string, string[]>;
  subtitles?: Record<string, string>;
  translatedLabel: string;
  bulletPrefix: string;
  calloutLabel: string;
}

const LOCALIZED_SLIDES: Partial<Record<LanguageCode, LocalizedOverrides>> = {
  bn: {
    translatedLabel: 'বাংলা অনুবাদ',
    bulletPrefix: 'মূল বিষয়:',
    calloutLabel: 'গুরুত্বপূর্ণ নোট',
    titles: {
      'memory-hierarchy': [
        'মেমোরি হায়ারার্কি ও ক্যাশিং',
        'লোকালিটির মূল নীতি',
        'গড় মেমোরি অ্যাক্সেস টাইম (AMAT)',
        'ক্যাশ ম্যাপিং তুলনা',
        'ক্যাশ ও RAM সামঞ্জস্য রাখার নিয়ম',
        'পরীক্ষার প্রস্তুতির সারসংক্ষেপ',
      ],
      'searching-algorithms': [
        'সার্চিং ও টাইম কমপ্লেক্সিটি',
        'লিনিয়ার সার্চ',
        'বাইনারি সার্চ',
        'সঠিক সার্চ পদ্ধতি নির্বাচন',
      ],
      'cellular-respiration': [
        'কোষীয় শ্বসন সংক্ষিপ্ত বিবরণ',
        'গ্লাইকোলাইসিস (সাইটোপ্লাজম)',
        'ক্রেবস চক্র ও ইলেকট্রন ট্রান্সপোর্ট',
        'ধাপ অনুযায়ী ATP উৎপাদন',
      ],
    },
    subtitles: {
      'memory-hierarchy': 'আধুনিক প্রসেসরগুলো কীভাবে একাধিক স্তরে গতি, ধারণক্ষমতা ও খরচের ভারসাম্য বজায় রাখে।',
      'searching-algorithms': 'সাজানো অ্যারেতে ক্রমিক অনুসন্ধান এবং ডিভাইড-অ্যান্ড-কনকার সার্চের তুলনা।',
      'cellular-respiration': 'জীবকোষ কীভাবে গ্লুকোজের রাসায়নিক শক্তিকে ব্যবহারযোগ্য ATP অণুতে রূপান্তর করে।',
    },
  },
  hi: {
    translatedLabel: 'हिन्दी अनुवाद',
    bulletPrefix: 'मुख्य बिंदु:',
    calloutLabel: 'महत्वपूर्ण टिप्पणी',
    titles: {
      'memory-hierarchy': [
        'मेमोरी पदानुक्रम और कैशिंग',
        'लोकैलिटी का सिद्धांत',
        'औसत मेमोरी एक्सेस समय (AMAT)',
        'कैश मैपिंग की तुलना',
        'कैश और RAM में संगति बनाए रखना',
        'परीक्षा तैयारी सारांश',
      ],
      'searching-algorithms': [
        'सर्चिंग और समय जटिलता',
        'लीनियर सर्च',
        'बाइनरी सर्च',
        'सही सर्च विधि का चयन',
      ],
      'cellular-respiration': [
        'कोशिकीय श्वसन अवलोकन',
        'ग्लाइकोलाइसिस (कोशिका द्रव्य)',
        'क्रेब्स चक्र और इलेक्ट्रॉन परिवहन',
        'चरणों के अनुसार ATP उत्पादन',
      ],
    },
    subtitles: {
      'memory-hierarchy': 'आधुनिक प्रोसेसर कई परतों में गति, क्षमता और लागत का संतुलन कैसे बनाते हैं।',
      'searching-algorithms': 'क्रमबद्ध एरे में क्रमिक खोज और डिवाइड-एंड-कॉनकर खोज की तुलना।',
      'cellular-respiration': 'जीवित कोशिकाएँ ग्लूकोज की रासायनिक ऊर्जा को उपयोगी ATP अणुओं में कैसे बदलती हैं।',
    },
  },
  ur: {
    translatedLabel: 'اردو ترجمہ',
    bulletPrefix: 'اہم نکتہ:',
    calloutLabel: 'اہم نوٹ',
    titles: {
      'memory-hierarchy': [
        'میموری ہیرارکی اور کیشنگ',
        'لوکیلیٹی کا اصول',
        'اوسط میموری رسائی کا وقت (AMAT)',
        'کیش میپنگ کا موازنہ',
        'کیش اور RAM میں ہم آہنگی',
        'امتحان کی تیاری کا خلاصہ',
      ],
      'searching-algorithms': [
        'سرچنگ اور ٹائم کمپلیکسٹی',
        'لینیئر سرچ',
        'بائنری سرچ',
        'درست سرچ طریقہ منتخب کریں',
      ],
      'cellular-respiration': [
        'خلیاتی تنفس کا جائزہ',
        'گلائکولائسس',
        'کریبس سائیکل اور الیکٹران ٹرانسپورٹ',
        'ATP کی پیداوار کا خلاصہ',
      ],
    },
    subtitles: {
      'memory-hierarchy': 'جدید پروسیسر رفتار، گنجائش اور لاگت میں توازن کیسے رکھتے ہیں۔',
    },
  },
  ta: {
    translatedLabel: 'தமிழ் மொழிபெயர்ப்பு',
    bulletPrefix: 'முக்கிய குறிப்பு:',
    calloutLabel: 'கவனிக்க வேண்டியது',
    titles: {
      'memory-hierarchy': [
        'நினைவக படிநிலை மற்றும் கேஷிங்',
        'இடவமைவு கோட்பாடு (Locality)',
        'சராசரி நினைவக அணுகல் நேரம்',
        'கேஷ் மேப்பிங் ஒப்பீடு',
        'கேஷ் மற்றும் RAM ஒத்திசைவு',
        'தேர்வு தயாரிப்பு சுருக்கம்',
      ],
    },
  },
  te: {
    translatedLabel: 'తెలుగు అనువాదం',
    bulletPrefix: 'ప్రధాన అంశం:',
    calloutLabel: 'ముఖ్య గమనిక',
    titles: {
      'memory-hierarchy': [
        'మెమొరీ క్రమానుగతం మరియు క్యాషింగ్',
        'లోకాలిటీ సూత్రం',
        'సగటు మెమొరీ యాక్సెస్ సమయం',
        'క్యాష్ మ్యాపింగ్ పోలిక',
        'క్యాష్ మరియు RAM స్థిరత్వం',
        'పరీక్షా సారాంశం',
      ],
    },
  },
  mr: {
    translatedLabel: 'मराठी भाषांतर',
    bulletPrefix: 'मुख्य मुद्दा:',
    calloutLabel: 'महत्वाची टीप',
    titles: {
      'memory-hierarchy': [
        'मेमरी श्रेणीरचना आणि कॅशिंग',
        'लोकॅलिटीचे तत्व',
        'सरासरी मेमरी प्रवेश वेळ (AMAT)',
        'कॅश मॅपिंग तुलना',
        'कॅश आणि RAM सुसंगतता',
        'परीक्षा तयारी सारांश',
      ],
    },
  },
  gu: {
    translatedLabel: 'ગુજરાતી અનુવાદ',
    bulletPrefix: 'મુખ્ય મુદ્દો:',
    calloutLabel: 'મહત્વની નોંધ',
    titles: {
      'memory-hierarchy': [
        'મેમરી હાયરાર્કી અને કેશિંગ',
        'લોકાલિટીનો સિદ્ધાંત',
        'સરેરાશ મેમરી એક્સેસ સમય',
        'કેશ મેપિંગ તુલના',
        'કેશ અને RAM સુસંગતતા',
        'પરીક્ષા તૈયારી સારાંશ',
      ],
    },
  },
  as: {
    translatedLabel: 'অসমীয়া অনুবাদ',
    bulletPrefix: 'মূল কথা:',
    calloutLabel: 'গুৰুত্বপূৰ্ণ টোকা',
    titles: {
      'memory-hierarchy': [
        'মেম’ৰি হায়াৰাৰ্কি আৰু কেচিং',
        'লোকেলিটিৰ নীতি',
        'গড় মেম’ৰি এক্সেছ সময় (AMAT)',
        'কেচ মেপিং তুলনা',
        'কেচ আৰু RAM সামঞ্জস্য',
        'পৰীক্ষাৰ প্ৰস্তুতিৰ সাৰাংশ',
      ],
    },
  },
};

export function getSampleSlidePair(
  deckId: string,
  slideIndex: number,
  sourceLang: LanguageCode,
  targetLang: LanguageCode
): { original: DemoSlideContent; translated: DemoSlideContent } {
  const deck = SAMPLE_DECKS[deckId] ?? SAMPLE_DECKS['memory-hierarchy'];
  const safeIdx = Math.max(0, Math.min(slideIndex, deck.englishSlides.length - 1));
  const base = deck.englishSlides[safeIdx];

  const sourceOverride = LOCALIZED_SLIDES[sourceLang];
  const targetOverride = LOCALIZED_SLIDES[targetLang];
  const targetInfo = getLanguageByCode(targetLang);

  const original: DemoSlideContent =
    sourceLang !== 'en' && sourceLang !== 'auto' && sourceOverride
      ? {
          ...base,
          title: sourceOverride.titles[deck.id]?.[safeIdx] ?? base.title,
          subtitle: safeIdx === 0 && sourceOverride.subtitles?.[deck.id] ? sourceOverride.subtitles[deck.id] : base.subtitle,
        }
      : base;

  const translated: DemoSlideContent = {
    ...base,
    kicker: `${targetInfo.nativeName} · Slide ${String(safeIdx + 1).padStart(2, '0')}`,
    title:
      targetOverride?.titles[deck.id]?.[safeIdx] ??
      (targetLang === 'en' ? base.title : `${base.title}`),
    subtitle:
      safeIdx === 0 && targetOverride?.subtitles?.[deck.id]
        ? targetOverride.subtitles[deck.id]
        : base.subtitle,
    bullets: base.bullets?.map((line) =>
      targetOverride && targetLang !== 'en' ? `${targetOverride.bulletPrefix} ${line}` : line
    ),
    callout: base.callout
      ? targetOverride && targetLang !== 'en'
        ? `${targetOverride.calloutLabel}: ${base.callout}`
        : base.callout
      : undefined,
    footerNote: `${targetInfo.name} view · Technical terms preserved`,
  };

  return { original, translated };
}

export function getSampleSlideSearchText(deckId: string, slideIndex: number, lang: LanguageCode): string {
  const deck = SAMPLE_DECKS[deckId] ?? SAMPLE_DECKS['memory-hierarchy'];
  const pair = getSampleSlidePair(deck.id, slideIndex, lang, lang);
  const s = pair.original;
  return [s.title, s.subtitle, s.formula, ...(s.bullets ?? []), s.callout].filter(Boolean).join(' ');
}
