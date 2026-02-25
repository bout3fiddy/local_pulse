import { createSignal } from 'solid-js';

const [openModalCount, setOpenModalCount] = createSignal(0);

export const isModalOpen = () => openModalCount() > 0;

export const incrementModalCount = () => {
  setOpenModalCount((prev) => prev + 1);
};

export const decrementModalCount = () => {
  setOpenModalCount((prev) => Math.max(0, prev - 1));
};
