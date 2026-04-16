import LegalPage from '@/content/legal/LegalPage';
import termsMarkdown from '@/content/legal/terms.md?raw';
import { usePageTitle } from '@/hooks/usePageTitle';

function Terms() {
  usePageTitle(() => 'Terms');
  return <LegalPage title="Terms of Service" markdown={termsMarkdown} />;
}

export default Terms;
