import { create } from 'zustand';
import { TransportStatus } from '../core/transport/Transport';

interface DeviceState {
  status: TransportStatus;
  device: string | null;
  firmware: string | null;
  battery: number | null;
  setStatus: (status: TransportStatus) => void;
  setHello: (payload: { device: string; fw: string }) => void;
  setBattery: (battery: number) => void;
  reset: () => void;
}

export const useDeviceStore = create<DeviceState>((set) => ({
  status: 'disconnected',
  device: null,
  firmware: null,
  battery: null,
  setStatus: (status) => set({ status }),
  setHello: ({ device, fw }) => set({ device, firmware: fw }),
  setBattery: (battery) => set({ battery }),
  reset: () => set({ status: 'disconnected', device: null, firmware: null, battery: null }),
}));
