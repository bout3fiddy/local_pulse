import LegalPage from '@/content/legal/LegalPage';
import termsMarkdown from '@/content/legal/terms.md?raw';

function Terms() {
  return <LegalPage title="Terms of Service" markdown={termsMarkdown} />;
}

export default Terms;
