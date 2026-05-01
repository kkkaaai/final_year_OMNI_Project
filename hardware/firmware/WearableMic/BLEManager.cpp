/*
 * BLEManager.cpp - BLE GATT Manager Implementation
 * Mic-only: Audio TX (notify) + Command RX (write)
 */

#include "BLEManager.h"
#include <Arduino.h>

BLEManager* BLEManager::_instance = nullptr;

// ========= Server Callbacks =========

class BLEManager::ServerCallbacks : public BLEServerCallbacks {
    void onConnect(BLEServer* pServer) {
        if (BLEManager::_instance) {
            BLEManager::_instance->_deviceConnected = true;
            Serial.println("BLE connected");
        }
    }

    void onDisconnect(BLEServer* pServer) {
        if (BLEManager::_instance) {
            BLEManager::_instance->_deviceConnected = false;
            Serial.println("BLE disconnected");
            BLEDevice::startAdvertising();
            Serial.println("BLE advertising restarted");
        }
    }
};

// ========= Command RX Callbacks =========

class BLEManager::CommandRxCallbacks : public BLECharacteristicCallbacks {
    void onWrite(BLECharacteristic* pCharacteristic) {
        if (!BLEManager::_instance || !BLEManager::_instance->_commandCallback) {
            return;
        }

        std::string value = pCharacteristic->getValue();
        if (value.length() == 0 || value.length() > 16) {
            return;  // Reject empty or oversized payloads
        }

        Serial.printf("BLE RX: %d bytes\n", value.length());
        BLEManager::_instance->_commandCallback->onCommandReceived(value.c_str());
    }
};

// ========= BLEManager Implementation =========

BLEManager::BLEManager()
    : _pServer(NULL)
    , _pService(NULL)
    , _pCharAudioTx(NULL)
    , _pCharCommandRx(NULL)
    , _deviceConnected(false)
    , _initialized(false)
    , _commandCallback(NULL) {
}

BLEManager::~BLEManager() {
    end();
}

bool BLEManager::begin(const char* deviceName) {
    if (_initialized) {
        return true;
    }

    _instance = this;

    BLEDevice::init(deviceName);
    BLEDevice::setMTU(517);

    _pServer = BLEDevice::createServer();
    _pServer->setCallbacks(new ServerCallbacks());

    _pService = _pServer->createService(SERVICE_UUID);

    // Audio TX: ESP32 -> Phone (notify)
    _pCharAudioTx = _pService->createCharacteristic(
        CHAR_AUDIO_TX_UUID,
        BLECharacteristic::PROPERTY_READ |
        BLECharacteristic::PROPERTY_NOTIFY
    );
    _pCharAudioTx->addDescriptor(new BLE2902());

    // Command RX: Phone -> ESP32 (write)
    _pCharCommandRx = _pService->createCharacteristic(
        CHAR_AUDIO_RX_UUID,
        BLECharacteristic::PROPERTY_WRITE
    );
    _pCharCommandRx->setCallbacks(new CommandRxCallbacks());

    _pService->start();

    BLEAdvertising* pAdvertising = BLEDevice::getAdvertising();
    pAdvertising->addServiceUUID(SERVICE_UUID);
    pAdvertising->setScanResponse(true);
    pAdvertising->setMinPreferred(0x06);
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
    if (!_initialized || !_deviceConnected || !_pCharAudioTx || !message) {
        return false;
    }

    _pCharAudioTx->setValue(message);
    _pCharAudioTx->notify();
    return true;
}
