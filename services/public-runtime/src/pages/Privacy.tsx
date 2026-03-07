import LegalPage from '@/content/legal/LegalPage';
import privacyMarkdown from '@/content/legal/privacy.md?raw';

function Privacy() {
  return <LegalPage title="Privacy Policy" markdown={privacyMarkdown} />;
}

export default Privacy;
