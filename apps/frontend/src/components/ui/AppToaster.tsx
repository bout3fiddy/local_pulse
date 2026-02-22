import { Toaster } from '@/components/solidui/toast';
import ToastContainer from './ToastContainer';

function AppToaster() {
  return (
    <>
      <Toaster class="mcp-toast-layer" />
      <ToastContainer />
    </>
  );
}

export default AppToaster;
