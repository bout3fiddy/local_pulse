import { render, screen, fireEvent } from '@solidjs/testing-library';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import ConsentModal from './ConsentModal';
import { buildConsentPreferences } from '@/lib/consent';

describe('ConsentModal', () => {
  const defaultProps = {
    open: true,
    preferences: buildConsentPreferences('none'),
    onOpenChange: vi.fn(),
    onSave: vi.fn(),
    onAcceptAll: vi.fn(),
    onReject: vi.fn(),
    onDeleteAnalytics: vi.fn(),
  };

  beforeEach(() => {
    vi.clearAllMocks();
  });

  describe('save button', () => {
    it('calls onSave with analytics enabled when toggled on', () => {
      render(() => <ConsentModal {...defaultProps} />);

      const analyticsCheckbox = screen.getByLabelText('Analytics');
      fireEvent.click(analyticsCheckbox);

      const saveButton = screen.getByRole('button', { name: /save/i });
      fireEvent.click(saveButton);

      expect(defaultProps.onSave).toHaveBeenCalledWith(
        expect.objectContaining({
          analytics: 'full',
        })
      );
    });

    it('calls onSave with analytics disabled when toggled off', () => {
      const propsWithAnalytics = {
        ...defaultProps,
        preferences: buildConsentPreferences('full'),
      };
      render(() => <ConsentModal {...propsWithAnalytics} />);

      const analyticsCheckbox = screen.getByLabelText('Analytics');
      fireEvent.click(analyticsCheckbox);

      const saveButton = screen.getByRole('button', { name: /save/i });
      fireEvent.click(saveButton);

      expect(defaultProps.onSave).toHaveBeenCalledWith(
        expect.objectContaining({
          analytics: 'none',
        })
      );
    });
  });

  describe('cancel button', () => {
    it('calls onOpenChange with false when clicked', () => {
      render(() => <ConsentModal {...defaultProps} />);

      const cancelButton = screen.getByRole('button', { name: /cancel/i });
      fireEvent.click(cancelButton);

      expect(defaultProps.onOpenChange).toHaveBeenCalledWith(false);
    });

    it('does not call onSave when cancelled', () => {
      render(() => <ConsentModal {...defaultProps} />);

      fireEvent.click(screen.getByLabelText('Analytics'));

      const cancelButton = screen.getByRole('button', { name: /cancel/i });
      fireEvent.click(cancelButton);

      expect(defaultProps.onSave).not.toHaveBeenCalled();
    });
  });

  describe('delete button', () => {
    it('calls onDeleteAnalytics when clicked', () => {
      render(() => <ConsentModal {...defaultProps} />);

      const deleteButton = screen.getByRole('button', { name: /delete my data/i });
      fireEvent.click(deleteButton);

      expect(defaultProps.onDeleteAnalytics).toHaveBeenCalled();
    });
  });

  describe('checkbox states', () => {
    it('reflects initial analytics preference as checked', () => {
      const propsWithAnalytics = {
        ...defaultProps,
        preferences: buildConsentPreferences('full'),
      };
      render(() => <ConsentModal {...propsWithAnalytics} />);

      const analyticsCheckbox = screen.getByLabelText('Analytics') as HTMLInputElement;
      expect(analyticsCheckbox.checked).toBe(true);
    });

    it('reflects initial analytics preference as unchecked', () => {
      render(() => <ConsentModal {...defaultProps} />);

      const analyticsCheckbox = screen.getByLabelText('Analytics') as HTMLInputElement;
      expect(analyticsCheckbox.checked).toBe(false);
    });

  });

  describe('modal content', () => {
    it('displays privacy settings title', () => {
      render(() => <ConsentModal {...defaultProps} />);

      expect(screen.getByText('Privacy settings')).toBeInTheDocument();
    });

    it('displays privacy description', () => {
      render(() => <ConsentModal {...defaultProps} />);

      expect(
        screen.getByText(/we never share your data with third parties/i)
      ).toBeInTheDocument();
    });

    it('uses a shrinkable scroll pane for consent body content', () => {
      render(() => <ConsentModal {...defaultProps} />);

      const analyticsLabel = screen.getByText('Analytics');
      const scrollPane = analyticsLabel.closest('.min-h-0');

      expect(scrollPane).toBeInTheDocument();
      expect(scrollPane).toHaveClass('overflow-y-auto');
    });
  });
});
