/**
 * Mock Hanko auth component for local development.
 *
 * Replicates the exact DOM structure and CSS class names that the real
 * <hanko-auth /> web component renders, so the production _auth.css
 * styles apply identically. Implements a simple state machine:
 *
 *   email → passcode (accept 111111) → signIn()
 *
 * This lets developers see and iterate on every auth UI state without
 * needing the live Hanko API.
 */

import { createSignal, onMount } from 'solid-js';
import { signIn } from '@/stores/auth';

type MockView = 'email' | 'passcode';

function MockHankoAuth() {
  const [view, setView] = createSignal<MockView>('email');
  const [email, setEmail] = createSignal('');
  const [error, setError] = createSignal<string | null>(null);
  const [notice, setNotice] = createSignal<string | null>(null);
  const digitRefs: HTMLInputElement[] = [];
  let emailRef: HTMLInputElement | undefined;

  onMount(() => emailRef?.focus());

  // ── Email handlers ──────────────────────────────────────────────

  const handleEmailSubmit = (e: SubmitEvent) => {
    e.preventDefault();
    if (!email().trim()) return;
    setView('passcode');
    setError(null);
    requestAnimationFrame(() => digitRefs[0]?.focus());
  };

  // ── Passcode handlers ──────────────────────────────────────────

  const checkCode = () => {
    const code = digitRefs.map((r) => r.value).join('');
    if (code.length < 6) return;
    if (code === '111111') {
      setError(null);
      setNotice(null);
      signIn();
    } else {
      setError('Wrong passcode. Please try again.');
      setNotice(null);
      clearDigits();
    }
  };

  const clearDigits = () => {
    digitRefs.forEach((r) => {
      r.value = '';
    });
    requestAnimationFrame(() => digitRefs[0]?.focus());
  };

  const handleDigitInput = (index: number, e: InputEvent) => {
    const input = e.target as HTMLInputElement;
    input.value = input.value.replace(/\D/g, '').slice(-1);
    if (input.value && index < 5) {
      digitRefs[index + 1]?.focus();
    }
    checkCode();
  };

  const handleDigitKeyDown = (index: number, e: KeyboardEvent) => {
    if (e.key === 'Backspace') {
      const input = e.target as HTMLInputElement;
      if (!input.value && index > 0) {
        digitRefs[index - 1].value = '';
        digitRefs[index - 1].focus();
      }
    }
  };

  const handlePaste = (e: ClipboardEvent) => {
    e.preventDefault();
    const paste = (e.clipboardData?.getData('text') ?? '').replace(/\D/g, '');
    for (let i = 0; i < 6 && i < paste.length; i++) {
      digitRefs[i].value = paste[i];
    }
    digitRefs[Math.min(paste.length, 5)]?.focus();
    if (paste.length >= 6) checkCode();
  };

  const handleBack = () => {
    setView('email');
    setError(null);
    setNotice(null);
    clearDigits();
  };

  const handleResend = () => {
    setError(null);
    setNotice('New code sent to your email.');
    clearDigits();
  };

  // ── Render ──────────────────────────────────────────────────────

  return (
    <hanko-auth style="display:block">
      {view() === 'email' ? (
        <>
          <div class="hanko_content">
            <h1 class="hanko_headline">Sign in</h1>
            <div class="hanko_errorBox" hidden />
            <form class="hanko_form" onSubmit={handleEmailSubmit}>
              <ul class="hanko_ul">
                <li class="hanko_li">
                  <div class="hanko_inputWrapper">
                    <input
                      ref={emailRef}
                      class="hanko_input"
                      type="email"
                      placeholder="you@example.com"
                      value={email()}
                      onInput={(e) => setEmail(e.currentTarget.value)}
                    />
                  </div>
                </li>
                <li class="hanko_li">
                  <button class="hanko_button hanko_primary" type="submit">
                    Continue
                  </button>
                </li>
              </ul>
            </form>
            <div class="hanko_divider">
              <span class="hanko_line" />
              <span class="hanko_text">or</span>
              <span class="hanko_line" />
            </div>
            <form class="hanko_form">
              <ul class="hanko_ul">
                <li class="hanko_li">
                  <button class="hanko_button hanko_secondary" type="button">
                    Sign in with a passkey
                  </button>
                </li>
              </ul>
            </form>
          </div>
          <div class="hanko_footer">
            <p class="hanko_paragraph">
              New here?{' '}
              <button type="button">Create account</button>
            </p>
          </div>
        </>
      ) : (
        <>
          <div class="hanko_content">
            <h1 class="hanko_headline">Enter passcode</h1>
            <p class="hanko_paragraph">
              Enter the passcode sent to your email address.
            </p>
            <p class="hanko_paragraph">
              <b>{email()}</b>
            </p>
            <div class="hanko_errorBox" hidden={!error()}>
              <span>{error()}</span>
            </div>
            <div class="hanko_noticeBox" hidden={!notice()}>
              <span>{notice()}</span>
            </div>
            <form class="hanko_form" onSubmit={(e) => e.preventDefault()}>
              <ul class="hanko_ul">
                <li class="hanko_li">
                  <div class="hanko_passcodeInputWrapper" onPaste={handlePaste}>
                    {[0, 1, 2, 3, 4, 5].map((i) => (
                      <div class="hanko_passcodeDigitWrapper">
                        <input
                          ref={(el) => {
                            digitRefs[i] = el;
                          }}
                          class="hanko_input"
                          type="text"
                          inputMode="numeric"
                          maxLength={1}
                          autocomplete="off"
                          onInput={(e) => handleDigitInput(i, e)}
                          onKeyDown={(e) => handleDigitKeyDown(i, e)}
                        />
                      </div>
                    ))}
                  </div>
                </li>
                <li class="hanko_li">
                  <button class="hanko_button hanko_primary" type="submit">
                    Continue
                  </button>
                </li>
              </ul>
            </form>
          </div>
          <div class="hanko_footer">
            <button type="button" onClick={handleBack}>
              Back
            </button>
            <button type="button" onClick={handleResend}>
              Send new code
            </button>
          </div>
        </>
      )}
    </hanko-auth>
  );
}

export default MockHankoAuth;
