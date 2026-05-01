import { Transport, TransportStatus, EventHandler, Unsubscribe } from './Transport';
import { PebbleCommand } from '../../shared/protocol';

/**
 * BLE transport stub. Mirrors `pebble_sdk.transport.ble.BleTransport` — both
 * will ship together once the battery unblocks BLE bring-up (see
 * hardware/PROTOCOL.md §4).
 *
 * Consumers should not special-case this class; the Transport interface is
 * unchanged and MockTransport / WSTransport already cover dev.
 */
export class BleTransport implements Transport {
  async connect(): Promise<void> {
    throw new Error(
      'BleTransport is stubbed until hardware BLE is unblocked. ' +
        'Use WSTransport (dev bridge) or MockTransport. See hardware/PROTOCOL.md §4.'
    );
  }

  async disconnect(): Promise<void> {
    // no-op
  }

  onEvent(_handler: EventHandler): Unsubscribe {
    return () => {};
  }

  async sendCommand(_cmd: PebbleCommand): Promise<void> {
    // no-op
  }

  status(): TransportStatus {
    return 'disconnected';
  }
}
