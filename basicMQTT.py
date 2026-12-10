#!/usr/bin/python3

import logging
import json
import os
from urllib.request import urlopen
from urllib.parse import quote

class basicMQTT:
  def __init__(self):
    self.connected = False

  def connect(self):
    self.connected = True

  def publish(self, subtopic, value, qos=1, retain=True):
    pass

  def disconnect(self):
    self.connected = False

  def status(self):
    pass

class pahoMQTT(basicMQTT):
  # Command line to monitor: mosquitto_sub -v -d -h localhost -t "#"
  def __init__(self):
    logging.info('Initializing pahoMQTT')
    global paho
    import paho.mqtt.client as paho

    # Pull in FPP setting needed for MQTT via API
    self.MQTTSettings = {}
    self.MQTTSettings['HostName'] = self.readAPISetting('HostName')['value']

    mqttInfo = self.readAPISetting('MQTTHost')
    self.MQTTSettings['MQTTHost'] = mqttInfo['value']

    if self.MQTTSettings['MQTTHost'] == '':
      logging.warning('MQTT Broker Host is not set. Check FPP Settings -> MQTT -> Broker Host value')
      raise Exception('Missing MQTT Host') # pylint: disable=broad-exception-raised

    for setting in mqttInfo['children']['*']:
      settingInfo = self.readAPISetting(setting)
      self.MQTTSettings[setting] = settingInfo['value'] if 'value' in settingInfo else ''

    # FPP 10.4+ leaves the value out of /api/settings for password-type settings (write-only over the API),
    # so read it from FPP's settings file. Only needed when a username is set; the API value is used if present
    if self.MQTTSettings.get('MQTTUsername', '') != '' and self.MQTTSettings.get('MQTTPassword', '') == '':
      self.MQTTSettings['MQTTPassword'] = self.readSettingsFile('MQTTPassword')
      if self.MQTTSettings['MQTTPassword'] == '':
        logging.warning('MQTT Username is set but no MQTT Password was found. Check FPP Settings -> MQTT -> Password value')

    if self.MQTTSettings['MQTTPort'] == '':
      logging.warning('MQTT Port value is missing, using default of 1883')
      self.MQTTSettings['MQTTPort'] = '1883'

    # Never write the password to the log - it ends up in the "Download log and config zip" users attach to issues
    logging.debug('MQTT Settings %s', {**self.MQTTSettings, 'MQTTPassword': '********' if self.MQTTSettings['MQTTPassword'] else ''})

    self.topicBase = f'falcon/player/{self.MQTTSettings["HostName"]}/plugin/Dynamic_RDS'
    if self.MQTTSettings["MQTTPrefix"] != '':
      self.topicBase = f'{self.MQTTSettings["MQTTPrefix"]}/{self.topicBase}'

    self.client = paho.Client()
    self.client.enable_logger()
    super().__init__()

  def connect(self):
    logging.info('Connecting to broker with pahoMQTT')
    self.client.on_connect = self.on_connect
    if self.MQTTSettings['MQTTUsername'] != '':
      self.client.username_pw_set(self.MQTTSettings['MQTTUsername'], self.MQTTSettings['MQTTPassword'])
    self.client.will_set(f'{self.topicBase}/ready', '-1', 0, True)
    self.client.connect_async(self.MQTTSettings['MQTTHost'], int(self.MQTTSettings['MQTTPort']))
    self.client.loop_start()

  def publish(self, subtopic, value, qos=1, retain=True):
    self.client.publish(f'{self.topicBase}/{subtopic}', value, qos, retain)

  def disconnect(self):
    logging.info('Disconnecting from broker')
    self.publish('ready', '0')
    self.client.loop_stop()
    self.client.disconnect()
    super().disconnect()

  def status(self):
    pass

  def on_connect(self, _client, _userdata, _flags, _rc):
    logging.info('Connected to broker with pahoMQTT')
    # TODO: Deal with rc for failures
    super().connect()

  def on_publish(self):
    pass

  def readSettingsFile(self, settingName):
    # Parses FPP's settings file the way FPP does (custom_parse_ini_file in www/common.php): split on the first '=',
    # trim, then strip one pair of outer double quotes. FPP writes values raw inside the quotes with no escaping,
    # so the value is not unescaped here - a password containing a backslash or quote must come through unchanged.
    # A later duplicate key wins, as it does when FPP loads the file
    value = ''
    settingsFile = os.path.join(os.getenv('MEDIADIR', '/home/fpp/media'), 'settings')
    try:
      with open(settingsFile, 'r', encoding='utf-8') as f:
        for line in f:
          key, sep, rawValue = line.strip().partition('=')
          if sep and key.strip() == settingName:
            value = rawValue.strip()
            if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
              value = value[1:-1]
    except Exception:
      logging.exception('readSettingsFile %s', settingName)
    return value

  def readAPISetting(self, settingName):
    try:
      with urlopen(f'http://localhost/api/settings/{quote(settingName)}', timeout=5) as response:
        return json.loads(response.read())
    except Exception:
      logging.exception("readAPISetting %s", settingName)
    return ''
