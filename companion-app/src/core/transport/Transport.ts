import { PebbleEvent, PebbleCommand } from '../../shared/protocol';

export type TransportStatus = 'disconnected' | 'connecting' | 'connected';

export type EventHandler = (event: PebbleEvent) => void;
export type Unsubscribe = () => void;

export interface Transport {
  connect(): Promise<void>;
  disconnect(): Promise<void>;
  onEvent(handler: EventHandler): Unsubscribe;
  sendCommand(cmd: PebbleCommand): Promise<void>;
  status(): TransportStatus;
}
