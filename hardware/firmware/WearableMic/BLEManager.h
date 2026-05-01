/*
 * BLEManager.h - BLE GATT Manager for WearableMic
 * Handles advertising, connection, audio TX notifications, and command RX
 */

#ifndef BLE_MANAGER_H
#define BLE_MANAGER_H

#include <BLEDevice.h>
#include <BLEServer.h>
#include <BLEUtils.h>
#include <BLE2902.h>
#include "config.h"

// Callback interface for commands received from the phone
class CommandCallback {
public:
    virtual ~CommandCallback() {}
    virtual void onCommandReceived(const char* command) = 0;
};

class BLEManager {
public:
    BLEManager();
    ~BLEManager();

    bool begin(const char* deviceName);
    void end();

    bool isConnected() const { return _deviceConnected; }

    // Send raw audio bytes via NOTIFY on Audio TX characteristic
    bool sendAudioData(uint8_t* data, size_t length);

    // Send text marker (e.g. RECORDING_START, RECORDING_END) via NOTIFY
    bool sendNotification(const char* message);

    void setCommandCallback(CommandCallback* callback) { _commandCallback = callback; }

    // Static instance for callbacks
    static BLEManager* _instance;

private:
    class ServerCallbacks;
    class CommandRxCallbacks;

    BLEServer* _pServer;
    BLEService* _pService;
    BLECharacteristic* _pCharAudioTx;
    BLECharacteristic* _pCharCommandRx;
    bool _deviceConnected;
    bool _initialized;
    CommandCallback* _commandCallback;
};

#endif // BLE_MANAGER_H
