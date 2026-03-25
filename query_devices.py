"""
Author: Ben Becker
Date: 2024-10-26

Description: This script queries the Azure IoT Hub for all devices
and modules, retrieves the reported properties for each module to
extract the image name and writes the results to a CSV file. The
script uses the Azure IoT SDK for Python and must be run in an
environment with the SDK installed.

Pre-requisites:
- Azure IoT Hub instance
- Azure IoT Edge devices with modules deployed
- Azure IoT SDK for Python installed with `pip install azure.iot.hub`
- Tabulate library installed with `pip install tabulate`
- Environment variable IOTHUB_CONNECTION_STRING set to the IoT Hub
    connection string with the Registry read permissions. To get the IoT
    Hub connection string, go to the Azure Portal, navigate to the IoT Hub
    resource, click on the "Security Settings" and then the
    "Shared access policies", select the "service" policy
    and copy the "Connection string-primary key".

Usage: python querymodules.py --filename <filename> --export_to_file
<True/False>
"""

import os
import sys
import csv
import logging
import argparse
from datetime import datetime
from azure.iot.hub import IoTHubRegistryManager
from tabulate import tabulate

# Argument parsing
parser = argparse.ArgumentParser(
    description='Query Azure IoT Hub and export module data.')
parser.add_argument(
    '--filename',
    type=str,
    default=datetime.now().strftime('%Y-%m-%dT%H%M.csv'),
    help='Output file name')
parser.add_argument(
    '--export_to_file',
    type=lambda x: x.lower() in ('true', '1', 'yes'),
    default=True,
    help='Export data to file')
args = parser.parse_args()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Load environment variables from .env file if it exists
env_file = '.env'
if os.path.exists(env_file):
    with open(env_file, 'r') as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith('#'):
                if '=' in line:
                    key, value = line.split('=', 1)
                    key = key.strip()
                    value = value.strip()
                    # Remove quotes if present
                    if value.startswith('"') and value.endswith('"'):
                        value = value[1:-1]
                    elif value.startswith("'") and value.endswith("'"):
                        value = value[1:-1]
                    os.environ[key] = value
                    logger.debug(f"Loaded {key} from .env")

try:
    connection_string = os.environ['IOTHUB_CONNECTION_STRING']
except KeyError:
    logger.error("Environment variable IOTHUB_CONNECTION_STRING is not set.")
    exit(1)

try:
    registry_manager = IoTHubRegistryManager(connection_string)
    devices = registry_manager.get_devices()
except Exception as e:
    logger.error(f"Failed to connect to IoT Hub: {e}")
    exit(1)

logger.info(f"Found {len(devices)} devices")
table_data = []

for device in devices:
    device_id = device.device_id
    module_twin = registry_manager.get_module_twin(device_id, "$edgeAgent")
    modules = registry_manager.get_modules(device.device_id)
    for module in modules:
        module_id = module.module_id
        clean_module_id = module_id.lstrip('$')
        container_image = (
            module_twin.properties.reported.get('systemModules', {})
            .get(clean_module_id, {}).get('settings', {}).get('image') or
            module_twin.properties.reported.get('modules', {})
            .get(clean_module_id, {}).get('settings', {}).get('image') or
            'N/A'
        )

        if container_image != 'N/A':
            try:
                module_name, module_version = (
                    container_image.split('/')[-1].split(':')
                )
            except ValueError:
                module_name = container_image.split('/')[-1]
                module_version = "unknown"
        else:
            module_name = "N/A"
            module_version = "N/A"

        module_name_version = f"{module_name}:{module_version}"

        table_data.append({
            'Device ID': device_id,
            'Module ID': module_id,
            'Container Image': container_image,
            'Module': module_name_version,
            'Module Name': module_name,
            'Module Version': module_version
        })

if args.export_to_file:
    try:
        with open(args.filename, 'w', newline='') as csvfile:
            writer = csv.DictWriter(
                csvfile,
                fieldnames=[
                    'Device ID', 'Module ID', 'Container Image',
                    'Module', 'Module Name', 'Module Version'
                ]
            )
            writer.writeheader()
            writer.writerows(table_data)
    except Exception as e:
        logger.error(
            f"Failed to write to file {args.filename}: {e}"
        )
else:
    headers = [
        'Device ID', 'Module ID', 'Container Image',
        'Module', 'Module Name', 'Module Version'
    ]
    print(tabulate(table_data, headers=headers, tablefmt='grid'))

# Suppress stderr to hide AMQP cleanup warnings
sys.stderr = open(os.devnull, 'w')
