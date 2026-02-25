import { Link } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';

export default function NotFoundPage() {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Page not found</CardTitle>
      </CardHeader>
      <CardContent>
        <p className="text-fg-tertiary text-sm mb-4">
          The analytics view you requested does not exist.
        </p>
        <Button asChild>
          <Link to="/">Back to overview</Link>
        </Button>
      </CardContent>
    </Card>
  );
}
