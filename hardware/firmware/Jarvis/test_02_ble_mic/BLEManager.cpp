#include "BLEManager.h"
#include <Arduino.h>

BLEManager* BLEManager::_instance = nullptr;

class BLEManager::ServerCallbacks : public BLEServerCallbacks {
    void onConnect(BLEServer* pServer) override {
        if (BLEManager::_instance) {
            BLEManager::_instance->_deviceConnected = true;
            Serial.println("BLE connected");
        }
    }
    void onDisconnect(BLEServer* pServer) override {
        if (BLEManager::_instance) {
            BLEManager::_instance->_deviceConnected = false;
            Serial.println("BLE disconnected");
            BLEDevice::startAdvertising();
            Serial.println("BLE advertising restarted");
        }
    }
};

class BLEManager::CommandRxCallbacks : public BLECharacteristicCallbacks {
    void onWrite(BLECharacteristic* pCharacteristic) override {
        if (!BLEManager::_instance || !BLEManager::_instance->_commandCallback) return;

        String value = pCharacteristic->getValue();
        if (value.length() == 0 || value.length() > 16) return;

        Serial.printf("BLE RX: %d bytes\n", value.length());
        BLEManager::_instance->_commandCallback->onCommandReceived(value.c_str());
    }
};

BLEManager::BLEManager()
    : _pServer(nullptr)
    , _pService(nullptr)
    , _pCharAudioTx(nullptr)
    , _pCharCommandRx(nullptr)
    , _deviceConnected(false)
    , _initialized(false)
    , _commandCallback(nullptr) {}

BLEManager::~BLEManager() { end(); }

bool BLEManager::begin(const char* deviceName) {
    if (_initialized) return true;
    _instance = this;

    Serial.printf("BLE step 1/7: init(%s)\n", deviceName);
    Serial.flush();
    BLEDevice::init(deviceName);

    Serial.println("BLE step 2/7: setMTU");
    Serial.flush();
    BLEDevice::setMTU(517);

    Serial.println("BLE step 3/7: createServer");
    Serial.flush();
    _pServer = BLEDevice::createServer();
    _pServer->setCallbacks(new ServerCallbacks());

    Serial.println("BLE step 4/7: createService");
    Serial.flush();
    _pService = _pServer->createService(SERVICE_UUID);

    Serial.println("BLE step 5/7: createCharacteristics");
    Serial.flush();
    _pCharAudioTx = _pService->createCharacteristic(
        CHAR_AUDIO_TX_UUID,
        BLECharacteristic::PROPERTY_READ | BLECharacteristic::PROPERTY_NOTIFY);
    _pCharAudioTx->addDescriptor(new BLE2902());

    _pCharCommandRx = _pService->createCharacteristic(
        CHAR_AUDIO_RX_UUID,
        BLECharacteristic::PROPERTY_WRITE);
    _pCharCommandRx->setCallbacks(new CommandRxCallbacks());

    Serial.println("BLE step 6/7: service->start");
    Serial.flush();
    _pService->start();

    Serial.println("BLE step 7/7: startAdvertising");
    Serial.flush();
    BLEAdvertising* pAdv = BLEDevice::getAdvertising();
    pAdv->addServiceUUID(SERVICE_UUID);
    pAdv->setScanResponse(true);
    pAdv->setMinPreferred(0x06);
    BLEDevice::startAdvertising();

    _initialized = true;
    Serial.println("BLE initialized and advertising");
    return true;
}

void BLEManager::end() {
    if (_initialized) {
        BLEDevice::deinit(true);
        _initialized = false;
        _deviceConnected = false;
    }
}

bool BLEManager::sendAudioData(uint8_t* data, size_t length) {
    if (!_initialized || !_deviceConnected || !_pCharAudioTx || !data || length == 0) {
        return false;
    }
    _pCharAudioTx->setValue(data, length);
    _pCharAudioTx->notify();
    return true;
}

bool BLEManager::sendNotification(const char* message) {
    if (!_initialized || !_deviceConnected || !_pCharAudioTx || !message) return false;
    _pCharAudioTx->setValue(message);
    _pCharAudioTx->notify();
    return true;
}
