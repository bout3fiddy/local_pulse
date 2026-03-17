import { render, screen, fireEvent } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import {
  MODAL_SURFACE_BASE_CLASS,
  MODAL_SURFACE_MD,
  MODAL_SURFACE_MD_SCROLLABLE,
  MODAL_SURFACE_MD_SCROLLABLE_NO_SHEET,
  ModalCloseButton,
  ModalHeader,
  buildModalSurfaceClass,
} from './modalPrimitives';

describe('modalPrimitives', () => {
  it('uses the shared modal surface class by default', () => {
    expect(MODAL_SURFACE_BASE_CLASS).toContain('modal-content');
    expect(MODAL_SURFACE_BASE_CLASS).toContain('border');
  });

  describe('surface class presets', () => {
    it('MODAL_SURFACE_MD matches buildModalSurfaceClass with md/sheet/non-scrollable', () => {
      expect(MODAL_SURFACE_MD).toBe(
        buildModalSurfaceClass({ size: 'md', mobileSheet: true, scrollable: false })
      );
    });

    it('MODAL_SURFACE_MD includes p-6 padding for non-scrollable', () => {
      expect(MODAL_SURFACE_MD).toContain('p-6');
    });

    it('MODAL_SURFACE_MD_SCROLLABLE matches buildModalSurfaceClass with md/sheet/scrollable', () => {
      expect(MODAL_SURFACE_MD_SCROLLABLE).toBe(
        buildModalSurfaceClass({ size: 'md', mobileSheet: true, scrollable: true })
      );
    });

    it('MODAL_SURFACE_MD_SCROLLABLE includes flex column overflow', () => {
      expect(MODAL_SURFACE_MD_SCROLLABLE).toContain('flex flex-col overflow-hidden');
    });

    it('MODAL_SURFACE_MD_SCROLLABLE includes mobile sheet class', () => {
      expect(MODAL_SURFACE_MD_SCROLLABLE).toContain('modal-content--sheet');
    });

    it('MODAL_SURFACE_MD_SCROLLABLE_NO_SHEET matches buildModalSurfaceClass without sheet', () => {
      expect(MODAL_SURFACE_MD_SCROLLABLE_NO_SHEET).toBe(
        buildModalSurfaceClass({ size: 'md', mobileSheet: false, scrollable: true })
      );
    });

    it('MODAL_SURFACE_MD_SCROLLABLE_NO_SHEET omits mobile sheet class', () => {
      expect(MODAL_SURFACE_MD_SCROLLABLE_NO_SHEET).not.toContain('modal-content--sheet');
    });
  });

  describe('ModalCloseButton', () => {
    it('renders a button with Close aria-label', () => {
      render(() => <ModalCloseButton onClose={() => {}} />);
      expect(screen.getByRole('button', { name: 'Close' })).toBeInTheDocument();
    });

    it('calls onClose when clicked', () => {
      const onClose = vi.fn();
      render(() => <ModalCloseButton onClose={onClose} />);
      fireEvent.click(screen.getByRole('button', { name: 'Close' }));
      expect(onClose).toHaveBeenCalledOnce();
    });

    it('applies the close-btn CSS class', () => {
      render(() => <ModalCloseButton onClose={() => {}} />);
      expect(screen.getByRole('button', { name: 'Close' })).toHaveClass('close-btn');
    });
  });

  describe('ModalHeader', () => {
    it('renders the title text', () => {
      render(() => <ModalHeader title="Test Title" onClose={() => {}} />);
      expect(screen.getByText('Test Title')).toBeInTheDocument();
    });

    it('renders the title in an h2 element', () => {
      render(() => <ModalHeader title="Heading" onClose={() => {}} />);
      expect(screen.getByRole('heading', { level: 2 })).toHaveTextContent('Heading');
    });

    it('renders titleSuffix when provided', () => {
      render(() => (
        <ModalHeader title="Sign in" titleSuffix="to continue" onClose={() => {}} />
      ));
      expect(screen.getByText('to continue')).toBeInTheDocument();
    });

    it('does not render suffix span when titleSuffix is omitted', () => {
      render(() => <ModalHeader title="Sign in" onClose={() => {}} />);
      const heading = screen.getByRole('heading', { level: 2 });
      expect(heading.querySelector('span')).toBeNull();
    });

    it('includes close button that calls onClose', () => {
      const onClose = vi.fn();
      render(() => <ModalHeader title="Title" onClose={onClose} />);
      fireEvent.click(screen.getByRole('button', { name: 'Close' }));
      expect(onClose).toHaveBeenCalledOnce();
    });

    it('uses default wrapper class when class prop is omitted', () => {
      const { container } = render(() => (
        <ModalHeader title="Title" onClose={() => {}} />
      ));
      const wrapper = container.firstElementChild as HTMLElement;
      expect(wrapper).toHaveClass('flex', 'items-center', 'justify-between', 'mb-4');
    });

    it('uses custom class when provided', () => {
      const { container } = render(() => (
        <ModalHeader
          title="Title"
          onClose={() => {}}
          class="flex items-center justify-between px-5 py-4"
        />
      ));
      const wrapper = container.firstElementChild as HTMLElement;
      expect(wrapper).toHaveClass('px-5', 'py-4');
      expect(wrapper).not.toHaveClass('mb-4');
    });
  });
});
