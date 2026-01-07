export interface FilePickerControls {
  registerFileInput: (el: HTMLInputElement) => void;
  triggerFilePicker: () => void;
  handleFileInputChange: (event: Event) => void;
}

export function useFilePicker(onFileSelected: (file: File) => void): FilePickerControls {
  let fileInputRef: HTMLInputElement | undefined;

  const registerFileInput = (el: HTMLInputElement) => {
    fileInputRef = el;
  };

  const triggerFilePicker = () => {
    fileInputRef?.click();
  };

  const handleFileInputChange = (event: Event) => {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    if (file) {
      onFileSelected(file);
    }
    input.value = '';
  };

  return {
    registerFileInput,
    triggerFilePicker,
    handleFileInputChange,
  };
}
