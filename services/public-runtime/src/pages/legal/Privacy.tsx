import LegalPage from '@/content/legal/LegalPage';
import privacyMarkdown from '@/content/legal/privacy.md?raw';
import { usePageTitle } from '@/hooks/usePageTitle';

function Privacy() {
  usePageTitle(() => 'Privacy');
  return <LegalPage title="Privacy Policy" markdown={privacyMarkdown} />;
}

export default Privacy;
