import { useEffect, useRef, useState, type FormEvent } from 'react';
import { ArrowRight, ChevronDown } from 'lucide-react';
import { SOURCE_LANGUAGE_OPTIONS, TARGET_LANGUAGE_OPTIONS } from '../data/languages';
import type { LanguageCode, UserProfile } from '../types';

interface OnboardingFlowProps {
  initialProfile?: UserProfile | null;
  onComplete: (profile: UserProfile) => void;
}

export function OnboardingFlow({ initialProfile, onComplete }: OnboardingFlowProps) {
  const [step, setStep] = useState<'name' | 'language'>(
    initialProfile?.name ? 'language' : 'name'
  );
  const [name, setName] = useState(initialProfile?.name ?? '');
  const [nameError, setNameError] = useState('');
  const nameInputRef = useRef<HTMLInputElement>(null);

  // Make typing work immediately when the welcome screen opens. Browser
  // autoFocus alone can run before the desktop window receives keyboard focus.
  useEffect(() => {
    if (step !== 'name') return undefined;
    const focusName = () => {
      const el = nameInputRef.current;
      if (el && document.activeElement !== el) {
        el.focus({ preventScroll: true });
      }
    };
    focusName();
    const t1 = window.setTimeout(focusName, 80);
    const t2 = window.setTimeout(focusName, 350);
    window.addEventListener('focus', focusName);
    return () => {
      window.clearTimeout(t1);
      window.clearTimeout(t2);
      window.removeEventListener('focus', focusName);
    };
  }, [step]);

  const [sourceLang, setSourceLang] = useState<LanguageCode>(
    initialProfile?.sourceLang ?? 'auto'
  );
  const [targetLang, setTargetLang] = useState<LanguageCode | ''>(
    initialProfile?.targetLang ?? ''
  );
  const [langError, setLangError] = useState('');

  const handleNameSubmit = (e: FormEvent) => {
    e.preventDefault();
    const trimmed = name.trim();
    if (!trimmed) {
      setNameError('Please enter your name.');
      return;
    }
    setNameError('');
    setStep('language');
  };

  const handleLanguageSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!targetLang) {
      setLangError('Please choose a translation language.');
      return;
    }
    if (sourceLang !== 'auto' && sourceLang === targetLang) {
      setLangError('Source and translation languages must be different.');
      return;
    }
    setLangError('');
    onComplete({
      name: name.trim(),
      sourceLang,
      targetLang,
      onboardingDone: true,
    });
  };

  if (step === 'name') {
    return (
      <section
        className="min-h-screen flex items-center justify-center p-7"
        style={{
          background:
            'radial-gradient(900px 420px at 50% 0%, rgba(88, 204, 2, 0.14), transparent 60%), var(--bg)',
        }}
      >
        <form
          onSubmit={handleNameSubmit}
          className="w-full max-w-[520px] rounded-[24px] p-8 sm:p-9 bg-[var(--panel)] border-2 border-[var(--line)] shadow-[0_6px_0_var(--lip),0_24px_60px_rgba(0,0,0,0.45)]"
        >
          <h1 className="text-[26px] font-black tracking-[-0.3px] text-white m-0 mb-[22px]">
            What&apos;s your name?
          </h1>
          <input
            ref={nameInputRef}
            type="text"
            value={name}
            onChange={(e) => {
              setName(e.target.value);
              if (nameError) setNameError('');
            }}
            placeholder="Enter your full name"
            autoComplete="name"
            autoFocus
            className="w-full px-4 py-[14px] rounded-[16px] border-2 border-[var(--line)] bg-[var(--bg)] text-white font-bold outline-none transition-colors focus:border-[var(--accent)] placeholder:text-[#6b818e]"
          />
          <button
            type="submit"
            className="sd-btn-primary w-full mt-4 py-[13px] px-5 text-[16px]"
          >
            Next
          </button>
          {nameError && (
            <p className="text-[#ff7777] text-[14px] font-bold mt-3 mb-0">{nameError}</p>
          )}
        </form>
      </section>
    );
  }

  return (
    <section
      className="min-h-screen flex items-center justify-center p-6 sm:p-8"
      style={{
        background:
          'radial-gradient(900px 420px at 50% 0%, rgba(88, 204, 2, 0.14), transparent 60%), var(--bg)',
      }}
    >
      <form
        onSubmit={handleLanguageSubmit}
        className="w-full max-w-[820px] flex flex-col items-center text-center"
      >
        <img
          src="./assets/aistudio/logo256_f2317dc6.png"
          alt="Slide Dictionary"
          className="w-16 h-16 rounded-[18px] shadow-[0_6px_0_rgba(0,0,0,0.3)] mb-6"
        />

        <h1 className="text-[clamp(30px,5vw,46px)] leading-[1.12] font-black tracking-[-0.02em] text-white m-0 mb-10 max-w-[600px]">
          Choose your language to translate
        </h1>

        <div className="w-full flex flex-col md:flex-row items-stretch md:items-center justify-center gap-4 md:gap-5">
          {/* Left: File detected language */}
          <div className="flex-1 bg-[var(--panel)] border-2 border-[var(--line)] shadow-[0_5px_0_var(--lip)] rounded-[22px] p-5 text-left">
            <label
              htmlFor="sourceLanguageSelect"
              className="block text-[13px] font-extrabold text-[var(--muted)] mb-2.5"
            >
              File detected language
            </label>
            <div className="relative">
              <select
                id="sourceLanguageSelect"
                value={sourceLang}
                onChange={(e) => {
                  setSourceLang(e.target.value as LanguageCode);
                  if (langError) setLangError('');
                }}
                aria-label="File detected language"
                className="w-full appearance-none pl-4 pr-11 py-3.5 rounded-[16px] border-2 border-[var(--line)] bg-[var(--bg)] text-white text-[16px] font-extrabold outline-none transition-colors focus:border-[var(--accent)] cursor-pointer"
              >
                {SOURCE_LANGUAGE_OPTIONS.map((lang) => (
                  <option key={lang.code} value={lang.code} className="bg-[#132128] text-white">
                    {lang.code === 'auto' ? 'Auto-detect' : lang.name}
                  </option>
                ))}
              </select>
              <ChevronDown
                size={20}
                className="pointer-events-none absolute right-3.5 top-1/2 -translate-y-1/2 text-[var(--muted)]"
              />
            </div>
          </div>

          {/* Center arrow matching user's sketch */}
          <div className="flex items-center justify-center shrink-0 py-1 md:py-0">
            <div className="w-14 h-14 rounded-full bg-[var(--panel2)] border-2 border-[var(--line)] shadow-[0_4px_0_var(--lip)] flex items-center justify-center text-[var(--accent2)] rotate-90 md:rotate-0">
              <ArrowRight size={28} strokeWidth={3} />
            </div>
          </div>

          {/* Right: Choose translation language */}
          <div className="flex-1 bg-[var(--panel)] border-2 border-[var(--line)] shadow-[0_5px_0_var(--lip)] rounded-[22px] p-5 text-left">
            <label
              htmlFor="targetLanguageSelect"
              className="block text-[13px] font-extrabold text-[var(--muted)] mb-2.5"
            >
              Choose translation language
            </label>
            <div className="relative">
              <select
                id="targetLanguageSelect"
                value={targetLang}
                onChange={(e) => {
                  setTargetLang(e.target.value as LanguageCode);
                  if (langError) setLangError('');
                }}
                aria-label="Choose translation language"
                className="w-full appearance-none pl-4 pr-11 py-3.5 rounded-[16px] border-2 border-[var(--line)] bg-[var(--bg)] text-white text-[16px] font-extrabold outline-none transition-colors focus:border-[var(--accent)] cursor-pointer"
              >
                <option value="" disabled className="bg-[#132128] text-[#afbec6]">
                  Select a language
                </option>
                {TARGET_LANGUAGE_OPTIONS.map((lang) => (
                  <option key={lang.code} value={lang.code} className="bg-[#132128] text-white">
                    {lang.name}
                  </option>
                ))}
              </select>
              <ChevronDown
                size={20}
                className="pointer-events-none absolute right-3.5 top-1/2 -translate-y-1/2 text-[var(--muted)]"
              />
            </div>
          </div>
        </div>

        <div className="min-h-[24px] mt-4">
          {langError && (
            <p className="text-[#ff7777] text-[14px] font-bold m-0" aria-live="polite">
              {langError}
            </p>
          )}
        </div>

        <button
          type="submit"
          className="sd-btn-primary w-full max-w-[300px] mt-2 py-[14px] px-7 text-[16px]"
        >
          Continue
        </button>
      </form>
    </section>
  );
}
