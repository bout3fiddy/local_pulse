import { Popover } from '@kobalte/core/popover';
import { createSignal, type JSX } from 'solid-js';
import CityList from '@/components/CityList';
import type { CityContextOption } from '@/utils/cityContext';

interface CityPickerPopoverProps {
  trigger: JSX.Element;
  options: CityContextOption[];
  activeCitySlug: string | null;
  onSelectCity: (slug: string | null) => void;
}

function CityPickerPopover(props: CityPickerPopoverProps) {
  const [open, setOpen] = createSignal(false);

  const handleOpenChange = (nextOpen: boolean) => {
    setOpen(nextOpen);
  };

  const handleSelect = (slug: string | null) => {
    props.onSelectCity(slug);
    setOpen(false);
  };

  return (
    <Popover
      gutter={20}
      placement="bottom-end"
      open={open()}
      onOpenChange={handleOpenChange}
    >
      <Popover.Trigger class="city-picker-popover-trigger" as="div">
        {props.trigger}
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content class="city-picker-popover-content">
          <CityList
            options={props.options}
            activeCitySlug={props.activeCitySlug}
            onSelectCity={handleSelect}
            autoFocus
          />
        </Popover.Content>
      </Popover.Portal>
    </Popover>
  );
}

export default CityPickerPopover;
