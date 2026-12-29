"""The helper that holds Bluetooth on a Mac: `--bluetooth-worker <socket>`. It announces the service, then passes the
bytes of each phone to DashHub through that local socket. It ends when DashHub closes its standard input."""
import json
import socket
import sys
import threading
import uuid

import objc
from Foundation import NSData, NSObject
from PyObjCTools import AppHelper

from ...mobile.bluetooth import SERVICE

INCOMING, POWERED = 1, 1
links = {}


def say(**what):
    print(json.dumps(what), file=sys.__stdout__, flush=True)


def record():
    def short(value):
        return NSData.dataWithBytes_length_(value.to_bytes(2, "big"), 2)

    channel = {"DataElementSize": 1, "DataElementType": 1, "DataElementValue": 22}
    return {"0001 - ServiceClassIDList": [NSData.dataWithBytes_length_(uuid.UUID(SERVICE).bytes, 16)],
            "0004 - ProtocolDescriptorList": [[short(0x0100)], [short(0x0003), channel]],
            "0100 - ServiceName*": "DashHub"}


class Phone(NSObject):
    def initWithChannel_path_(self, channel, path):
        self = objc.super(Phone, self).init()
        self.channel = channel
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.connect(path)
        threading.Thread(target=self.pump, daemon=True).start()
        return self

    @objc.python_method
    def pump(self):
        size = max(64, min(1000, self.channel.getMTU()))
        try:
            while data := self.sock.recv(size):
                self.performSelectorOnMainThread_withObject_waitUntilDone_("send:", NSData.dataWithBytes_length_(data, len(data)), True)
        except OSError:
            pass
        AppHelper.callAfter(self.channel.closeChannel)

    def send_(self, data):
        self.channel.writeSync_length_(bytes(data), len(data))

    def rfcommChannelData_data_length_(self, channel, data, length):
        try:
            self.sock.sendall(bytes(data[:length]))
        except OSError:
            channel.closeChannel()

    def rfcommChannelClosed_(self, channel):
        links.pop(channel.objectID(), None)
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.sock.close()


class Door(NSObject):
    def opened_channel_(self, notice, channel):
        try:
            phone = Phone.alloc().initWithChannel_path_(channel, self.path)
        except OSError:
            channel.closeChannel()
            return
        links[channel.objectID()] = phone
        channel.setDelegate_(phone)


def main(path):
    import IOBluetooth

    host = IOBluetooth.IOBluetoothHostController.defaultController()
    address = host.addressAsString() if host else None
    if not address:
        return say(error="missing")
    if host.powerState() != POWERED:
        return say(error="off")
    published = IOBluetooth.IOBluetoothSDPServiceRecord.publishedServiceRecordWithDictionary_(record())
    status, channel = published.getRFCOMMChannelID_(None) if published else (1, 0)
    if status:
        return say(error="failed")
    door = Door.alloc().init()
    door.path = path
    IOBluetooth.IOBluetoothRFCOMMChannel.registerForChannelOpenNotifications_selector_withChannelID_direction_(door, "opened:channel:", channel, INCOMING)

    def follow():
        sys.stdin.buffer.read()
        AppHelper.callAfter(AppHelper.stopEventLoop)

    threading.Thread(target=follow, daemon=True).start()
    say(address=address.replace("-", ":").upper())
    AppHelper.runConsoleEventLoop()
    published.removeServiceRecord()
