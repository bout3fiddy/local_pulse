import { Link } from 'react-router-dom';
import { ArrowRight } from 'lucide-react';
import { Button } from '@/components/ui/button';

interface CardLinkProps {
  to: string;
  label?: string;
}

export default function CardLink({ to, label = 'View more' }: CardLinkProps) {
  return (
    <Button variant="ghost" size="sm" asChild className="group gap-1.5 text-muted-foreground hover:text-foreground">
      <Link to={to}>
        {label}
        <ArrowRight className="size-3.5 transition-transform duration-150 group-hover:translate-x-0.5" />
      </Link>
    </Button>
  );
}
