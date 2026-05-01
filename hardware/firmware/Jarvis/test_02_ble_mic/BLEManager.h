#ifndef BLE_MANAGER_H
#define BLE_MANAGER_H

#include <BLEDevice.h>
#include <BLEServer.h>
#include <BLEUtils.h>
#include <BLE2902.h>
#include "config.h"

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

    bool sendAudioData(uint8_t* data, size_t length);
    bool sendNotification(const char* message);

    void setCommandCallback(CommandCallback* callback) { _commandCallback = callback; }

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

#endif
