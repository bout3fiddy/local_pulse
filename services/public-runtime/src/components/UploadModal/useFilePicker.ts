export interface FilePickerControls {
  registerFileInput: (el: HTMLInputElement) => void;
  triggerFilePicker: () => void;
  handleFileInputChange: (event: Event) => void;
}

export function useFilePicker(onFilesSelected: (files: File[]) => void): FilePickerControls {
  let fileInputRef: HTMLInputElement | undefined;

  const registerFileInput = (el: HTMLInputElement) => {
    fileInputRef = el;
  };

  const triggerFilePicker = () => {
    fileInputRef?.click();
  };

  const handleFileInputChange = (event: Event) => {
    const input = event.target as HTMLInputElement;
    const files = Array.from(input.files ?? []);
    if (files.length > 0) {
      onFilesSelected(files);
    }
    input.value = '';
  };

  return {
    registerFileInput,
    triggerFilePicker,
    handleFileInputChange,
  };
}
