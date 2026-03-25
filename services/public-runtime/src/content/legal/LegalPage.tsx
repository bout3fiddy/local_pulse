import { Header, Footer } from '@/components/layout';
import { LEGAL_CONTACT_EMAIL, LEGAL_EFFECTIVE_DATE } from './constants';
import { renderLegalMarkdown } from './legalMarkdownRenderer';

interface LegalPageProps {
  title: string;
  markdown: string;
}

/**
 * Generic legal page renderer. Accepts a title and raw markdown string,
 * substitutes constants (email, date), converts to HTML via `marked` with
 * legal-specific CSS classes, and renders the full page layout.
 *
 * Content is trusted first-party markdown — `innerHTML` is safe here.
 */
function LegalPage(props: LegalPageProps) {
  const html = () => {
    const interpolated = props.markdown
      .replaceAll('{{LEGAL_CONTACT_EMAIL}}', LEGAL_CONTACT_EMAIL)
      .replaceAll('{{LEGAL_EFFECTIVE_DATE}}', LEGAL_EFFECTIVE_DATE);
    return renderLegalMarkdown(interpolated);
  };

  return (
    <>
      <Header />
      <div style="background-color: var(--color-bg-secondary); min-height: calc(100vh - 64px);">
        <main class="mx-auto max-w-[56rem] px-4 py-8 md:px-6">
          <div class="legal-container">
            <header class="legal-header">
              <h1 class="legal-title">{props.title}</h1>
              <p class="legal-meta">Effective date: {LEGAL_EFFECTIVE_DATE}</p>
            </header>

            {/* eslint-disable-next-line solid/no-innerhtml -- trusted first-party legal copy */}
            <article class="legal-body" innerHTML={html()} />
          </div>
        </main>
        <Footer />
      </div>
    </>
  );
}

export default LegalPage;
