import { Link } from 'react-router-dom';
import { ArrowRight } from 'lucide-react';

interface CardLinkProps {
  to: string;
  label?: string;
}

export default function CardLink({ to, label = 'View more' }: CardLinkProps) {
  return (
    <Link
      to={to}
      className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground transition-colors"
    >
      {label}
      <ArrowRight className="size-3" />
    </Link>
  );
}
