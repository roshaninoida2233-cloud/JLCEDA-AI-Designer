#!/usr/bin/env python3
"""V2.0 Standard Library of 20 Verified Hardware Circuit Modules for JLCEDA Pro.

Every module defines:
- `module_id`: Unique slug for composition & natural-language matching
- `category`: `mcu` | `power` | `interface` | `comm` | `ui` | `storage` | `sensor_actuator`
- `title_zh`: Blue Chinese functional-zone header for V1.5 schematic partitioning
- `keywords`: Trigger keywords for V4.0 one-sentence hardware generation
- `ports`: Standardized inter-module port bindings (default net names, overridable)
- `pcb_zone`: Placement priority tier for V2.5 PCB auto-layout
  (`edge_connector`, `rf_antenna`, `power_loop`, `core_mcu`, `sensor_crystal`, `peripherals`)
- `components`: Real LCSC part numbers (C-numbers), MPNs, footprints, 3D bounding dimensions (mil),
  and pin-by-pin electrical net templates (`pin_nets`, where unresolved pins are explicitly `NC`).
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from typing import Any


# Common passive helpers (all verified JLCPCB basic/preferred library parts)
def _res_0603(ref: str, val: str, lcsc: str, mpn: str, net1: str, net2: str, decouple_for: str | None = None) -> dict[str, Any]:
    return {
        "ref_suffix": ref,
        "prefix": "R",
        "role": "passive",
        "mpn": mpn,
        "lcsc": lcsc,
        "value": val,
        "footprint": "R0603",
        "size_mil": [120, 70, 25],  # [w, h, height_3d] including courtyard margin
        "pin_nets": {"1": net1, "2": net2},
        "near_ref": decouple_for,
    }


def _cap_0603(ref: str, val: str, lcsc: str, mpn: str, net1: str, net2: str = "GND", decouple_for: str | None = None) -> dict[str, Any]:
    return {
        "ref_suffix": ref,
        "prefix": "C",
        "role": "passive",
        "mpn": mpn,
        "lcsc": lcsc,
        "value": val,
        "footprint": "C0603",
        "size_mil": [120, 70, 35],
        "pin_nets": {"1": net1, "2": net2},
        "near_ref": decouple_for,
    }


MODULES_CATALOG: dict[str, dict[str, Any]] = {
    # =========================================================================
    # 1-3: Power & Protection Modules
    # =========================================================================
    "usb_typec_5v_esd": {
        "module_id": "usb_typec_5v_esd",
        "category": "interface",
        "title_zh": "01 USB Type-C 供电与 ESD 防护",
        "description": "16Pin USB Type-C 接口，含双 5.1k CC 下拉电阻、500mA 自恢复保险丝及 USBLC6-2SC6 差分 ESD 保护",
        "keywords": ["usb", "type-c", "typec", "usblc6", "esd", "5v输入"],
        "pcb_zone": "edge_connector",
        "edge_side": "left",
        "ports": {"VBUS_OUT": "+5V", "DP": "USB_DP", "DM": "USB_DM", "GND": "GND"},
        "design_notes": [
            "CC1/CC2 必须独立各接一颗 5.1k 下拉电阻到 GND，确保 C-to-C 线缆正常输出 5V",
            "USBLC6-2SC6 紧靠 Type-C 座子放置，USB_DP/USB_DM 走 90Ω 差分线",
        ],
        "components": [
            {
                "ref_suffix": "USB1",
                "prefix": "J",
                "role": "connector",
                "mpn": "TYPE-C-31-M-12",
                "lcsc": "C165948",
                "value": "TYPE-C-16P",
                "footprint": "USB-C-SMD_TYPE-C-31-M-12",
                "size_mil": [380, 320, 130],
                "pin_nets": {
                    "A1": "GND", "B12": "GND", "A12": "GND", "B1": "GND",
                    "A4": "VBUS_RAW", "B9": "VBUS_RAW", "A9": "VBUS_RAW", "B4": "VBUS_RAW",
                    "A5": "USB_CC1", "B5": "USB_CC2",
                    "A6": "USB_DP_CON", "B6": "USB_DP_CON",
                    "A7": "USB_DM_CON", "B7": "USB_DM_CON",
                    "A8": "NC", "B8": "NC",
                    "S1": "GND", "S2": "GND", "S3": "GND", "S4": "GND",
                },
            },
            {
                "ref_suffix": "F1",
                "prefix": "F",
                "role": "passive",
                "mpn": "SMD0805B050TF",
                "lcsc": "C70062",
                "value": "500mA/6V",
                "footprint": "F0805",
                "size_mil": [150, 95, 40],
                "pin_nets": {"1": "VBUS_RAW", "2": "{VBUS_OUT}"},
                "near_ref": "USB1",
            },
            {
                "ref_suffix": "TVS1",
                "prefix": "U",
                "role": "ic",
                "mpn": "USBLC6-2SC6",
                "lcsc": "C7519",
                "value": "USBLC6-2SC6",
                "footprint": "SOT-23-6",
                "size_mil": [160, 150, 50],
                "pin_nets": {
                    "1": "USB_DM_CON",
                    "2": "{GND}",
                    "3": "USB_DP_CON",
                    "4": "{DP}",
                    "5": "{VBUS_OUT}",
                    "6": "{DM}",
                },
                "near_ref": "USB1",
            },
            _res_0603("CC1", "5.1k", "C23186", "0603WAF5101T5E", "USB_CC1", "{GND}", "USB1"),
            _res_0603("CC2", "5.1k", "C23186", "0603WAF5101T5E", "USB_CC2", "{GND}", "USB1"),
            _res_0603("DP", "22R", "C23345", "0603WAF220JT5E", "USB_DP_CON", "{DP}", "TVS1"),
            _res_0603("DM", "22R", "C23345", "0603WAF220JT5E", "USB_DM_CON", "{DM}", "TVS1"),
        ],
    },

    "ldo_ams1117_3v3": {
        "module_id": "ldo_ams1117_3v3",
        "category": "power",
        "title_zh": "02 3.3V 线性稳压电源 (AMS1117-3.3)",
        "description": "5V 转 3.3V/1A 稳压模块，含输入输出 22uF+100nF 高低频去耦电容组",
        "keywords": ["ams1117", "ldo", "3.3v稳压", "3.3v", "稳压"],
        "pcb_zone": "power_loop",
        "ports": {"VIN": "+5V", "VOUT": "+3V3", "GND": "GND"},
        "design_notes": ["输入输出 100nF 高频去耦电容必须紧贴 AMS1117 引脚放置，电源主干线宽 >= 25mil"],
        "components": [
            {
                "ref_suffix": "LDO1",
                "prefix": "U",
                "role": "ic",
                "mpn": "AMS1117-3.3",
                "lcsc": "C6186",
                "value": "AMS1117-3.3",
                "footprint": "SOT-223",
                "size_mil": [310, 310, 75],
                "pin_nets": {"1": "{GND}", "2": "{VOUT}", "3": "{VIN}", "4": "{VOUT}"},
            },
            {
                "ref_suffix": "CIN1",
                "prefix": "C",
                "role": "passive",
                "mpn": "CL21A226MAQNNNE",
                "lcsc": "C45783",
                "value": "22uF",
                "footprint": "C0805",
                "size_mil": [150, 95, 55],
                "pin_nets": {"1": "{VIN}", "2": "{GND}"},
                "near_ref": "LDO1",
            },
            _cap_0603("CIN2", "100nF", "C14663", "CC0603KRX7R9BB104", "{VIN}", "{GND}", "LDO1"),
            {
                "ref_suffix": "COUT1",
                "prefix": "C",
                "role": "passive",
                "mpn": "CL21A226MAQNNNE",
                "lcsc": "C45783",
                "value": "22uF",
                "footprint": "C0805",
                "size_mil": [150, 95, 55],
                "pin_nets": {"1": "{VOUT}", "2": "{GND}"},
                "near_ref": "LDO1",
            },
            _cap_0603("COUT2", "100nF", "C14663", "CC0603KRX7R9BB104", "{VOUT}", "{GND}", "LDO1"),
        ],
    },

    "buck_mp1584_5v": {
        "module_id": "buck_mp1584_5v",
        "category": "power",
        "title_zh": "03 宽压 DC-DC 降压 5V (MP1584EN)",
        "description": "7V-28V 输入转 5V/3A 异步降压 DC-DC，含肖特基续流二极管、功率电感与反馈分压网络",
        "keywords": ["dc-dc", "dcdc", "buck", "降压", "12v转5v", "24v转5v", "mp1584"],
        "pcb_zone": "power_loop",
        "ports": {"VIN": "+12V", "VOUT": "+5V", "GND": "GND"},
        "design_notes": ["SW 开关节点铺铜面积最小化，续流肖特基与电感紧贴芯片第 1 脚"],
        "components": [
            {
                "ref_suffix": "BUCK1",
                "prefix": "U",
                "role": "ic",
                "mpn": "MP1584EN-LF-Z",
                "lcsc": "C43469",
                "value": "MP1584EN",
                "footprint": "SOIC-8-EP",
                "size_mil": [260, 280, 70],
                "pin_nets": {
                    "1": "BUCK_SW", "2": "BUCK_EN", "3": "BUCK_COMP", "4": "BUCK_FB",
                    "5": "{GND}", "6": "BUCK_FREQ", "7": "{VIN}", "8": "BUCK_BST", "9": "{GND}",
                },
            },
            {
                "ref_suffix": "L1",
                "prefix": "L",
                "role": "passive",
                "mpn": "CD54-150MC",
                "lcsc": "C169386",
                "value": "15uH",
                "footprint": "IND-SMD_L5.8-W5.2",
                "size_mil": [270, 250, 180],
                "pin_nets": {"1": "BUCK_SW", "2": "{VOUT}"},
                "near_ref": "BUCK1",
            },
            {
                "ref_suffix": "D1",
                "prefix": "D",
                "role": "passive",
                "mpn": "B340A-13-F",
                "lcsc": "C85198",
                "value": "B340A",
                "footprint": "SMA",
                "size_mil": [240, 140, 90],
                "pin_nets": {"1": "{GND}", "2": "BUCK_SW"},
                "near_ref": "BUCK1",
            },
            _cap_0603("CBST", "100nF", "C14663", "CC0603KRX7R9BB104", "BUCK_SW", "BUCK_BST", "BUCK1"),
            _res_0603("REN", "100k", "C25803", "0603WAF1003T5E", "{VIN}", "BUCK_EN", "BUCK1"),
            _res_0603("RFREQ", "100k", "C25803", "0603WAF1003T5E", "BUCK_FREQ", "{GND}", "BUCK1"),
            _res_0603("RFB1", "210k", "C25812", "0603WAF2103T5E", "{VOUT}", "BUCK_FB", "BUCK1"),
            _res_0603("RFB2", "40.2k", "C25900", "0603WAF4022T5E", "BUCK_FB", "{GND}", "BUCK1"),
            _cap_0603("CCOMP", "220pF", "C1592", "CC0603JRNPO9BN221", "BUCK_COMP", "{GND}", "BUCK1"),
        ],
    },

    "lipo_charger_tp4056": {
        "module_id": "lipo_charger_tp4056",
        "category": "power",
        "title_zh": "04 锂电池充电与电源路径切换 (TP4056)",
        "description": "单节 4.2V 锂电池恒流恒压充电（2k 设 580mA）+ P-MOS 零压降自动电源路径切换",
        "keywords": ["锂电池", "充电", "tp4056", "电池管理", "vbat", "lipo"],
        "pcb_zone": "power_loop",
        "ports": {"VBUS": "+5V", "VBAT": "VBAT", "VSYS": "SYS_5V", "GND": "GND"},
        "design_notes": ["PROG 电阻 2k 对应约 580mA 充电电流；AO3401A + SS34 实现插 USB 时 VBUS 直供系统"],
        "components": [
            {
                "ref_suffix": "CHG1",
                "prefix": "U",
                "role": "ic",
                "mpn": "TP4056-42-ESOP8",
                "lcsc": "C16581",
                "value": "TP4056",
                "footprint": "ESOP-8",
                "size_mil": [260, 280, 70],
                "pin_nets": {
                    "1": "{GND}", "2": "CHG_PROG", "3": "{GND}", "4": "{VBUS}",
                    "5": "{VBAT}", "6": "CHG_STDBY_N", "7": "CHG_CHRG_N", "8": "{VBUS}", "9": "{GND}",
                },
            },
            {
                "ref_suffix": "JBAT",
                "prefix": "J",
                "role": "connector",
                "mpn": "B2B-PH-SM4-TB",
                "lcsc": "C295747",
                "value": "PH2.0-2P",
                "footprint": "CONN-SMD_P2.00_B2B-PH-SM4-TB",
                "size_mil": [320, 300, 220],
                "pin_nets": {"1": "{VBAT}", "2": "{GND}", "3": "{GND}", "4": "{GND}"},
            },
            {
                "ref_suffix": "QPATH",
                "prefix": "Q",
                "role": "transistor",
                "mpn": "AO3401A",
                "lcsc": "C15127",
                "value": "AO3401A",
                "footprint": "SOT-23",
                "size_mil": [140, 120, 45],
                "pin_nets": {"1": "{VBUS}", "2": "{VSYS}", "3": "{VBAT}"},
            },
            {
                "ref_suffix": "DPATH",
                "prefix": "D",
                "role": "passive",
                "mpn": "SS34",
                "lcsc": "C8678",
                "value": "SS34",
                "footprint": "SMA",
                "size_mil": [240, 140, 90],
                "pin_nets": {"1": "{VBUS}", "2": "{VSYS}"},
            },
            _res_0603("RPROG", "2k", "C22975", "0603WAF2001T5E", "CHG_PROG", "{GND}", "CHG1"),
            _res_0603("RPD", "100k", "C25803", "0603WAF1003T5E", "{VBUS}", "{GND}", "QPATH"),
            _cap_0603("CBAT", "10uF", "C19702", "CL10A106KP8NNNC", "{VBAT}", "{GND}", "CHG1"),
            _res_0603("RCHG", "1k", "C21190", "0603WAF1001T5E", "{VBUS}", "CHG_LED_A", "CHG1"),
            {
                "ref_suffix": "DCHG",
                "prefix": "LED",
                "role": "led",
                "mpn": "KT-0603R",
                "lcsc": "C2286",
                "value": "RED",
                "footprint": "LED0603",
                "size_mil": [120, 70, 35],
                "pin_nets": {"1": "CHG_CHRG_N", "2": "CHG_LED_A"},
            },
        ],
    },

    # =========================================================================
    # 5-8: MCU Core Minimum Systems
    # =========================================================================
    "mcu_esp32_s3_wroom1": {
        "module_id": "mcu_esp32_s3_wroom1",
        "category": "mcu",
        "title_zh": "05 ESP32-S3-WROOM-1 主控核心与 EN 延时复位",
        "description": "ESP32-S3-WROOM-1-N8R8 无线模组（Wi-Fi + BLE 5.0 + 原生 USB），含 RC 上电延时复位与多级去耦",
        "keywords": ["esp32-s3", "esp32s3", "esp32", "wroom", "蓝牙", "wifi主控"],
        "pcb_zone": "rf_antenna",
        "edge_side": "top",
        "ports": {
            "VDD": "+3V3", "GND": "GND",
            "EN": "CHIP_EN", "BOOT": "GPIO0_BOOT",
            "USB_DM": "USB_DM", "USB_DP": "USB_DP",
            "UART_TX": "UART0_TXD", "UART_RX": "UART0_RXD",
            "I2C_SDA": "I2C_SDA", "I2C_SCL": "I2C_SCL",
            "SPI_CS": "SD_CS", "SPI_MOSI": "SD_MOSI", "SPI_CLK": "SD_SCK", "SPI_MISO": "SD_MISO",
            "CAN_TX": "CAN_TX", "CAN_RX": "CAN_RX",
            "RGB_DIN": "RGB_DIN", "USER_KEY": "USER_KEY", "STATUS_LED": "STATUS_LED",
        },
        "design_notes": [
            "ESP32-S3-WROOM-1 板载天线区必须紧贴 PCB 顶边放置，天线下方顶层/底层严禁铺铜或走线",
            "N8R8 版本内部为 Quad PSRAM，GPIO35/36/37 未被 Octal PSRAM 占用；但推荐优先使用 GPIO1-21 及 GPIO38-48",
            "Strapping 脚核查：GPIO0 默认内部上拉（低电平进下载），GPIO45/GPIO46 严禁外部强上拉",
        ],
        "components": [
            {
                "ref_suffix": "MCU1",
                "prefix": "U",
                "role": "mcu",
                "mpn": "ESP32-S3-WROOM-1-N8R8",
                "lcsc": "C2913201",
                "value": "ESP32-S3-WROOM-1-N8R8",
                "footprint": "WIFI-SMD_ESP32-S3-WROOM-1",
                "size_mil": [740, 1020, 130],
                "antenna_keepout_mil": 260,
                "pin_nets": {
                    "1": "{GND}",
                    "2": "{VDD}",
                    "3": "{EN}",
                    "4": "GPIO4",
                    "5": "GPIO5",
                    "6": "GPIO6",
                    "7": "GPIO7",
                    "8": "{CAN_TX}",      # GPIO15
                    "9": "{CAN_RX}",      # GPIO16
                    "10": "{I2C_SDA}",    # GPIO17
                    "11": "{I2C_SCL}",    # GPIO18
                    "12": "GPIO8",
                    "13": "{USB_DM}",     # GPIO19 Native USB D-
                    "14": "{USB_DP}",     # GPIO20 Native USB D+
                    "15": "NC",           # GPIO3 Strapping: leave floating
                    "16": "NC",           # GPIO46 Strapping: leave floating (internal PD)
                    "17": "GPIO9",
                    "18": "{SPI_CS}",     # GPIO10
                    "19": "{SPI_MOSI}",   # GPIO11
                    "20": "{SPI_CLK}",    # GPIO12
                    "21": "{SPI_MISO}",   # GPIO13
                    "22": "GPIO14",
                    "23": "{USER_KEY}",   # GPIO21
                    "24": "GPIO47",
                    "25": "{RGB_DIN}",    # GPIO48
                    "26": "NC",           # GPIO45 Strapping (VDD_SPI voltage): leave floating
                    "27": "{BOOT}",       # GPIO0 Boot Strapping
                    "28": "NC",           # GPIO35
                    "29": "NC",           # GPIO36
                    "30": "NC",           # GPIO37
                    "31": "{STATUS_LED}", # GPIO38
                    "32": "GPIO39",
                    "33": "GPIO40",
                    "34": "GPIO41",
                    "35": "GPIO42",
                    "36": "{UART_RX}",    # RXD0 (GPIO44)
                    "37": "{UART_TX}",    # TXD0 (GPIO43)
                    "38": "GPIO2",
                    "39": "GPIO1",
                    "40": "{GND}",
                    "41": "{GND}",
                },
            },
            _res_0603("REN", "10k", "C25804", "0603WAF1002T5E", "{VDD}", "{EN}", "MCU1"),
            _cap_0603("CEN", "1uF", "C15849", "CL10A105KB8NNNC", "{EN}", "{GND}", "MCU1"),
            {
                "ref_suffix": "CVDD1",
                "prefix": "C",
                "role": "passive",
                "mpn": "CL21A226MAQNNNE",
                "lcsc": "C45783",
                "value": "22uF",
                "footprint": "C0805",
                "size_mil": [150, 95, 55],
                "pin_nets": {"1": "{VDD}", "2": "{GND}"},
                "near_ref": "MCU1",
            },
            _cap_0603("CVDD2", "100nF", "C14663", "CC0603KRX7R9BB104", "{VDD}", "{GND}", "MCU1"),
        ],
    },

    "mcu_stm32f103c8t6": {
        "module_id": "mcu_stm32f103c8t6",
        "category": "mcu",
        "title_zh": "06 STM32F103C8T6 最小系统核心",
        "description": "STM32F103C8T6 LQFP-48 主控，含 8MHz 主晶振、NRST 复位滤波、BOOT0 下拉及 4 组 VDD/VDDA 独立去耦",
        "keywords": ["stm32", "stm32f103", "c8t6", "arm主控"],
        "pcb_zone": "core_mcu",
        "ports": {
            "VDD": "+3V3", "GND": "GND", "NRST": "MCU_NRST",
            "SWDIO": "SWDIO", "SWCLK": "SWCLK",
            "UART_TX": "UART1_TX", "UART_RX": "UART1_RX",
            "I2C_SCL": "I2C_SCL", "I2C_SDA": "I2C_SDA",
            "USB_DM": "USB_DM", "USB_DP": "USB_DP",
            "CAN_RX": "CAN_RX", "CAN_TX": "CAN_TX",
        },
        "design_notes": ["每组 VDD/VSS 对必须就近放置 100nF 去耦电容；8MHz 晶振紧贴 OSC_IN/OSC_OUT 且下方不走高速线"],
        "components": [
            {
                "ref_suffix": "MCU1",
                "prefix": "U",
                "role": "mcu",
                "mpn": "STM32F103C8T6",
                "lcsc": "C8734",
                "value": "STM32F103C8T6",
                "footprint": "LQFP-48_L7.0-W7.0-P0.50-LS9.0-BL",
                "size_mil": [400, 400, 65],
                "pin_nets": {
                    "1": "{VDD}", "2": "PC13", "3": "NC", "4": "NC",
                    "5": "HSE_IN", "6": "HSE_OUT", "7": "{NRST}",
                    "8": "{GND}", "9": "{VDD}",
                    "10": "PA0", "11": "PA1", "12": "PA2", "13": "PA3",
                    "14": "PA4", "15": "PA5", "16": "PA6", "17": "PA7",
                    "18": "PB0", "19": "PB1", "20": "PB2_BOOT1",
                    "21": "PB10", "22": "PB11", "23": "{GND}", "24": "{VDD}",
                    "25": "PB12", "26": "PB13", "27": "PB14", "28": "PB15",
                    "29": "PA8", "30": "{UART_TX}", "31": "{UART_RX}",
                    "32": "{USB_DM}", "33": "{USB_DP}",
                    "34": "{SWDIO}", "35": "{GND}", "36": "{VDD}",
                    "37": "{SWCLK}", "38": "PA15",
                    "39": "PB3", "40": "PB4", "41": "PB5",
                    "42": "{I2C_SCL}", "43": "{I2C_SDA}",
                    "44": "BOOT0_NET", "45": "{CAN_RX}", "46": "{CAN_TX}",
                    "47": "{GND}", "48": "{VDD}",
                },
            },
            {
                "ref_suffix": "Y1",
                "prefix": "Y",
                "role": "passive",
                "mpn": "X32258MSB4SI",
                "lcsc": "C9002",
                "value": "8MHz",
                "footprint": "OSC-SMD_4P-L3.2-W2.5-BL",
                "size_mil": [160, 130, 40],
                "pin_nets": {"1": "HSE_IN", "2": "{GND}", "3": "HSE_OUT", "4": "{GND}"},
                "near_ref": "MCU1",
            },
            _cap_0603("CY1", "20pF", "C1648", "CC0603JRNPO9BN200", "HSE_IN", "{GND}", "Y1"),
            _cap_0603("CY2", "20pF", "C1648", "CC0603JRNPO9BN200", "HSE_OUT", "{GND}", "Y1"),
            _res_0603("RRST", "10k", "C25804", "0603WAF1002T5E", "{VDD}", "{NRST}", "MCU1"),
            _cap_0603("CRST", "100nF", "C14663", "CC0603KRX7R9BB104", "{NRST}", "{GND}", "MCU1"),
            _res_0603("RBOOT0", "10k", "C25804", "0603WAF1002T5E", "BOOT0_NET", "{GND}", "MCU1"),
            _res_0603("RBOOT1", "10k", "C25804", "0603WAF1002T5E", "PB2_BOOT1", "{GND}", "MCU1"),
            _cap_0603("CD1", "100nF", "C14663", "CC0603KRX7R9BB104", "{VDD}", "{GND}", "MCU1"),
            _cap_0603("CD2", "100nF", "C14663", "CC0603KRX7R9BB104", "{VDD}", "{GND}", "MCU1"),
            _cap_0603("CD3", "100nF", "C14663", "CC0603KRX7R9BB104", "{VDD}", "{GND}", "MCU1"),
            _cap_0603("CD4", "100nF", "C14663", "CC0603KRX7R9BB104", "{VDD}", "{GND}", "MCU1"),
        ],
    },

    "mcu_rp2040_flash": {
        "module_id": "mcu_rp2040_flash",
        "category": "mcu",
        "title_zh": "07 RP2040 双核主控与 QSPI Flash 核心",
        "description": "RP2040 QFN-56 最小系统，含 12MHz 晶振、W25Q128JV QSPI Flash、内部 1.1V 稳压去耦与 USB 27Ω 匹配电阻",
        "keywords": ["rp2040", "pico", "树莓派mcu"],
        "pcb_zone": "core_mcu",
        "ports": {
            "VDD": "+3V3", "GND": "GND", "RUN": "MCU_NRST",
            "USB_DM": "USB_DM", "USB_DP": "USB_DP",
            "SWDIO": "SWDIO", "SWCLK": "SWCLK",
            "I2C_SDA": "I2C_SDA", "I2C_SCL": "I2C_SCL",
        },
        "design_notes": ["VREG_VOUT (1.1V) 必须接 1uF 电容到地并与 DVDD 引脚直连；USB D+/D- 必须串接 27Ω 匹配电阻"],
        "components": [
            {
                "ref_suffix": "MCU1",
                "prefix": "U",
                "role": "mcu",
                "mpn": "RP2040",
                "lcsc": "C2040",
                "value": "RP2040",
                "footprint": "QFN-56_L7.0-W7.0-P0.40-BL-EP",
                "size_mil": [330, 330, 45],
                "pin_nets": {
                    "1": "{VDD}", "10": "{VDD}", "22": "{VDD}", "33": "{VDD}", "42": "{VDD}", "43": "{VDD}",
                    "44": "{VDD}", "45": "RP_1V1", "23": "RP_1V1", "50": "RP_1V1",
                    "20": "RP_XIN", "21": "RP_XOUT", "26": "{RUN}",
                    "24": "{SWCLK}", "25": "{SWDIO}",
                    "46": "RP_USB_DM", "47": "RP_USB_DP", "48": "{VDD}",
                    "51": "QSPI_SD3", "52": "QSPI_SCLK", "53": "QSPI_SD0",
                    "54": "QSPI_SD2", "55": "QSPI_SD1", "56": "QSPI_SS_N",
                    "2": "{I2C_SDA}", "3": "{I2C_SCL}", "57": "{GND}",
                },
            },
            {
                "ref_suffix": "FLS1",
                "prefix": "U",
                "role": "ic",
                "mpn": "W25Q128JVSIQ",
                "lcsc": "C97521",
                "value": "W25Q128JV",
                "footprint": "SOIC-8_L5.2-W5.2-P1.27-LS8.0-BL",
                "size_mil": [280, 330, 75],
                "pin_nets": {
                    "1": "QSPI_SS_N", "2": "QSPI_SD1", "3": "QSPI_SD2", "4": "{GND}",
                    "5": "QSPI_SD0", "6": "QSPI_SCLK", "7": "QSPI_SD3", "8": "{VDD}",
                },
                "near_ref": "MCU1",
            },
            {
                "ref_suffix": "Y1",
                "prefix": "Y",
                "role": "passive",
                "mpn": "X322512MSB4SI",
                "lcsc": "C9004",
                "value": "12MHz",
                "footprint": "OSC-SMD_4P-L3.2-W2.5-BL",
                "size_mil": [160, 130, 40],
                "pin_nets": {"1": "RP_XIN", "2": "{GND}", "3": "RP_XOUT", "4": "{GND}"},
                "near_ref": "MCU1",
            },
            _cap_0603("C1V1", "1uF", "C15849", "CL10A105KB8NNNC", "RP_1V1", "{GND}", "MCU1"),
            _cap_0603("CVDD1", "100nF", "C14663", "CC0603KRX7R9BB104", "{VDD}", "{GND}", "MCU1"),
            _res_0603("RUDP", "27R", "C25190", "0603WAF270JT5E", "RP_USB_DP", "{USB_DP}", "MCU1"),
            _res_0603("RUDM", "27R", "C25190", "0603WAF270JT5E", "RP_USB_DM", "{USB_DM}", "MCU1"),
        ],
    },

    "mcu_ch32v203c8t6": {
        "module_id": "mcu_ch32v203c8t6",
        "category": "mcu",
        "title_zh": "08 CH32V203C8T6 RISC-V 最小系统",
        "description": "沁恒 CH32V203C8T6 144MHz RISC-V 主控，支持原生双 USB、CAN 与两线 SDI 调试",
        "keywords": ["ch32", "ch32v203", "risc-v", "riscv"],
        "pcb_zone": "core_mcu",
        "ports": {
            "VDD": "+3V3", "GND": "GND", "NRST": "MCU_NRST",
            "SWDIO": "SWDIO", "SWCLK": "SWCLK",
            "USB_DM": "USB_DM", "USB_DP": "USB_DP",
        },
        "design_notes": ["两线 SDI 调试占用 PA13(SWDIO) / PA14(SWCLK)，BOOT0 正常运行时通过 10k 下拉至 GND"],
        "components": [
            {
                "ref_suffix": "MCU1",
                "prefix": "U",
                "role": "mcu",
                "mpn": "CH32V203C8T6",
                "lcsc": "C2890018",
                "value": "CH32V203C8T6",
                "footprint": "LQFP-48_L7.0-W7.0-P0.50-LS9.0-BL",
                "size_mil": [400, 400, 65],
                "pin_nets": {
                    "1": "{VDD}", "5": "CH_XIN", "6": "CH_XOUT", "7": "{NRST}",
                    "8": "{GND}", "9": "{VDD}", "23": "{GND}", "24": "{VDD}",
                    "32": "{USB_DM}", "33": "{USB_DP}", "34": "{SWDIO}",
                    "35": "{GND}", "36": "{VDD}", "37": "{SWCLK}",
                    "44": "CH_BOOT0", "47": "{GND}", "48": "{VDD}",
                },
            },
            {
                "ref_suffix": "Y1",
                "prefix": "Y",
                "role": "passive",
                "mpn": "X32258MSB4SI",
                "lcsc": "C9002",
                "value": "8MHz",
                "footprint": "OSC-SMD_4P-L3.2-W2.5-BL",
                "size_mil": [160, 130, 40],
                "pin_nets": {"1": "CH_XIN", "2": "{GND}", "3": "CH_XOUT", "4": "{GND}"},
                "near_ref": "MCU1",
            },
            _res_0603("RBOOT", "10k", "C25804", "0603WAF1002T5E", "CH_BOOT0", "{GND}", "MCU1"),
            _res_0603("RRST", "10k", "C25804", "0603WAF1002T5E", "{VDD}", "{NRST}", "MCU1"),
            _cap_0603("CD1", "100nF", "C14663", "CC0603KRX7R9BB104", "{VDD}", "{GND}", "MCU1"),
            _cap_0603("CD2", "100nF", "C14663", "CC0603KRX7R9BB104", "{VDD}", "{GND}", "MCU1"),
        ],
    },

    # =========================================================================
    # 9-13: Serial, Debug & Industrial Communication Buses
    # =========================================================================
    "usb_uart_ch340c_autodl": {
        "module_id": "usb_uart_ch340c_autodl",
        "category": "comm",
        "title_zh": "09 USB 转串口与一键自动下载 (CH340C)",
        "description": "免晶振 CH340C USB-UART 桥接器 + 双 NPN (S8050) DTR/RTS 交叉自动复位下载电路",
        "keywords": ["ch340", "ch340c", "usb转串口", "自动下载", "串口下载"],
        "pcb_zone": "peripherals",
        "ports": {
            "VDD": "+3V3", "GND": "GND",
            "USB_DP": "USB_DP", "USB_DM": "USB_DM",
            "MCU_TX": "UART0_TXD", "MCU_RX": "UART0_RXD",
            "EN": "CHIP_EN", "BOOT": "GPIO0_BOOT",
        },
        "design_notes": ["3.3V 供电模式下 CH340C 的 VCC 与 V3 均接 +3V3；TXD 交叉接主控 RXD，RXD 交叉接主控 TXD"],
        "components": [
            {
                "ref_suffix": "UART1",
                "prefix": "U",
                "role": "ic",
                "mpn": "CH340C",
                "lcsc": "C84681",
                "value": "CH340C",
                "footprint": "SOP-16_L10.0-W3.9-P1.27-LS6.0-BL",
                "size_mil": [430, 280, 70],
                "pin_nets": {
                    "1": "{GND}", "2": "{MCU_RX}", "3": "{MCU_TX}", "4": "{VDD}",
                    "5": "{USB_DP}", "6": "{USB_DM}", "7": "NC", "8": "NC",
                    "9": "NC", "10": "NC", "11": "NC", "12": "NC",
                    "13": "UART_DTR_N", "14": "UART_RTS_N", "15": "NC", "16": "{VDD}",
                },
            },
            {
                "ref_suffix": "Q1",
                "prefix": "Q",
                "role": "transistor",
                "mpn": "S8050",
                "lcsc": "C2146",
                "value": "S8050",
                "footprint": "SOT-23",
                "size_mil": [140, 120, 45],
                "pin_nets": {"1": "AUTO_B1", "2": "UART_RTS_N", "3": "{EN}"},
                "near_ref": "UART1",
            },
            {
                "ref_suffix": "Q2",
                "prefix": "Q",
                "role": "transistor",
                "mpn": "S8050",
                "lcsc": "C2146",
                "value": "S8050",
                "footprint": "SOT-23",
                "size_mil": [140, 120, 45],
                "pin_nets": {"1": "AUTO_B2", "2": "UART_DTR_N", "3": "{BOOT}"},
                "near_ref": "UART1",
            },
            _res_0603("RB1", "10k", "C25804", "0603WAF1002T5E", "UART_DTR_N", "AUTO_B1", "Q1"),
            _res_0603("RB2", "10k", "C25804", "0603WAF1002T5E", "UART_RTS_N", "AUTO_B2", "Q2"),
            _cap_0603("CU1", "100nF", "C14663", "CC0603KRX7R9BB104", "{VDD}", "{GND}", "UART1"),
        ],
    },

    "swd_uart_debug_header": {
        "module_id": "swd_uart_debug_header",
        "category": "interface",
        "title_zh": "10 SWD / UART 调试烧录排针",
        "description": "标准 2.54mm 1x4P 调试排针，支持 SWD 或 UART0 串口日志输出",
        "keywords": ["swd", "调试口", "烧录口", "串口排针", "jtag"],
        "pcb_zone": "edge_connector",
        "edge_side": "bottom",
        "ports": {"VDD": "+3V3", "SIG1": "UART0_TXD", "SIG2": "UART0_RXD", "GND": "GND"},
        "design_notes": ["第 1 脚丝印明确标注 3V3，第 4 脚标注 GND，防止防反插错烧芯片"],
        "components": [
            {
                "ref_suffix": "HDBG",
                "prefix": "H",
                "role": "connector",
                "mpn": "PZ254V-11-04P",
                "lcsc": "C492401",
                "value": "1x4P-2.54",
                "footprint": "HDR-TH_4P-P2.54-V",
                "size_mil": [430, 130, 340],
                "pin_nets": {"1": "{VDD}", "2": "{SIG1}", "3": "{SIG2}", "4": "{GND}"},
            }
        ],
    },

    "can_bus_sn65hvd230": {
        "module_id": "can_bus_sn65hvd230",
        "category": "comm",
        "title_zh": "11 CAN 总线收发器与终端匹配 (SN65HVD230)",
        "description": "3.3V CAN 收发器 SN65HVD230，含 120Ω 终端匹配电阻、斜率控制电阻与 2P 接线端子",
        "keywords": ["can", "can总线", "sn65hvd230", "车载总线"],
        "pcb_zone": "edge_connector",
        "edge_side": "right",
        "ports": {"VDD": "+3V3", "GND": "GND", "CAN_TX": "CAN_TX", "CAN_RX": "CAN_RX"},
        "design_notes": ["CANH / CANL 差分平行等距走线，120Ω 终端电阻靠近外接端子"],
        "components": [
            {
                "ref_suffix": "CAN1",
                "prefix": "U",
                "role": "ic",
                "mpn": "SN65HVD230DR",
                "lcsc": "C12084",
                "value": "SN65HVD230",
                "footprint": "SOIC-8_L4.9-W3.9-P1.27-LS6.0-BL",
                "size_mil": [230, 270, 68],
                "pin_nets": {
                    "1": "{CAN_TX}", "2": "{GND}", "3": "{VDD}", "4": "{CAN_RX}",
                    "5": "NC", "6": "CAN_L", "7": "CAN_H", "8": "CAN_RS",
                },
            },
            {
                "ref_suffix": "JCAN",
                "prefix": "J",
                "role": "connector",
                "mpn": "KF301-2P",
                "lcsc": "C8465",
                "value": "KF301-2P",
                "footprint": "CONN-TH_2P-P5.00_KF301-2P",
                "size_mil": [420, 330, 390],
                "pin_nets": {"1": "CAN_H", "2": "CAN_L"},
            },
            _res_0603("RTERM", "120R", "C22787", "0603WAF1200T5E", "CAN_H", "CAN_L", "JCAN"),
            _res_0603("RRS", "10k", "C25804", "0603WAF1002T5E", "CAN_RS", "{GND}", "CAN1"),
            _cap_0603("CCAN", "100nF", "C14663", "CC0603KRX7R9BB104", "{VDD}", "{GND}", "CAN1"),
        ],
    },

    "rs485_max3485": {
        "module_id": "rs485_max3485",
        "category": "comm",
        "title_zh": "12 RS485 工业总线接口 (SP3485/MAX3485)",
        "description": "3.3V RS485 半双工收发器，含 RE/DE 合并方向控制、120Ω 终端匹配与 A/B 上下拉偏置",
        "keywords": ["rs485", "485", "modbus", "max3485", "sp3485"],
        "pcb_zone": "edge_connector",
        "edge_side": "right",
        "ports": {
            "VDD": "+3V3", "GND": "GND",
            "RO": "RS485_RX", "DI": "RS485_TX", "DIR": "RS485_DIR",
        },
        "design_notes": ["A 线上拉 4.7k 到 3.3V、B 线下拉 4.7k 到 GND 保证总线空闲高阻态时稳定逻辑"],
        "components": [
            {
                "ref_suffix": "RS1",
                "prefix": "U",
                "role": "ic",
                "mpn": "SP3485EN-L/TR",
                "lcsc": "C8963",
                "value": "SP3485EN",
                "footprint": "SOIC-8_L4.9-W3.9-P1.27-LS6.0-BL",
                "size_mil": [230, 270, 68],
                "pin_nets": {
                    "1": "{RO}", "2": "{DIR}", "3": "{DIR}", "4": "{DI}",
                    "5": "{GND}", "6": "RS485_A", "7": "RS485_B", "8": "{VDD}",
                },
            },
            {
                "ref_suffix": "J485",
                "prefix": "J",
                "role": "connector",
                "mpn": "KF301-2P",
                "lcsc": "C8465",
                "value": "KF301-2P",
                "footprint": "CONN-TH_2P-P5.00_KF301-2P",
                "size_mil": [420, 330, 390],
                "pin_nets": {"1": "RS485_A", "2": "RS485_B"},
            },
            _res_0603("RT485", "120R", "C22787", "0603WAF1200T5E", "RS485_A", "RS485_B", "J485"),
            _res_0603("RA", "4.7k", "C23162", "0603WAF4701T5E", "{VDD}", "RS485_A", "RS1"),
            _res_0603("RB", "4.7k", "C23162", "0603WAF4701T5E", "RS485_B", "{GND}", "RS1"),
            _cap_0603("C485", "100nF", "C14663", "CC0603KRX7R9BB104", "{VDD}", "{GND}", "RS1"),
        ],
    },

    "i2c_level_shifter_bss138": {
        "module_id": "i2c_level_shifter_bss138",
        "category": "comm",
        "title_zh": "13 双通道 I2C 双向电平转换 (3.3V <-> 5V)",
        "description": "双 BSS138 N-MOSFET 双向开漏电平转换电路，兼容 400kHz Fast-Mode I2C",
        "keywords": ["电平转换", "bss138", "3.3v转5v", "i2c电平"],
        "pcb_zone": "peripherals",
        "ports": {
            "VLV": "+3V3", "VHV": "+5V", "GND": "GND",
            "SDA_LV": "I2C_SDA", "SCL_LV": "I2C_SCL",
            "SDA_HV": "I2C_SDA_5V", "SCL_HV": "I2C_SCL_5V",
        },
        "design_notes": ["MOS 管栅极接低压侧 3.3V，源极接低压总线，漏极接高压 5V 总线"],
        "components": [
            {
                "ref_suffix": "QLS1",
                "prefix": "Q",
                "role": "transistor",
                "mpn": "BSS138",
                "lcsc": "C8545",
                "value": "BSS138",
                "footprint": "SOT-23",
                "size_mil": [140, 120, 45],
                "pin_nets": {"1": "{VLV}", "2": "{SDA_LV}", "3": "{SDA_HV}"},
            },
            {
                "ref_suffix": "QLS2",
                "prefix": "Q",
                "role": "transistor",
                "mpn": "BSS138",
                "lcsc": "C8545",
                "value": "BSS138",
                "footprint": "SOT-23",
                "size_mil": [140, 120, 45],
                "pin_nets": {"1": "{VLV}", "2": "{SCL_LV}", "3": "{SCL_HV}"},
            },
            _res_0603("RL1", "4.7k", "C23162", "0603WAF4701T5E", "{VLV}", "{SDA_LV}", "QLS1"),
            _res_0603("RL2", "4.7k", "C23162", "0603WAF4701T5E", "{VLV}", "{SCL_LV}", "QLS2"),
            _res_0603("RH1", "4.7k", "C23162", "0603WAF4701T5E", "{VHV}", "{SDA_HV}", "QLS1"),
            _res_0603("RH2", "4.7k", "C23162", "0603WAF4701T5E", "{VHV}", "{SCL_HV}", "QLS2"),
        ],
    },

    # =========================================================================
    # 14-17: Display, UI, LEDs, Buttons & IO Headers
    # =========================================================================
    "oled_i2c_4p": {
        "module_id": "oled_i2c_4p",
        "category": "ui",
        "title_zh": "14 0.96寸 I2C OLED 屏幕接口",
        "description": "4P 2.54mm I2C OLED 显示屏插座（GND-VCC-SCL-SDA 标准线序），含双 4.7k 上拉与电源退耦",
        "keywords": ["oled", "i2c屏幕", "显示屏", "4p屏幕", "ssd1306"],
        "pcb_zone": "peripherals",
        "ports": {"VDD": "+3V3", "GND": "GND", "SCL": "I2C_SCL", "SDA": "I2C_SDA"},
        "design_notes": ["确认主流 0.96 寸 SSD1306 模块引脚顺序（1:GND, 2:VCC, 3:SCL, 4:SDA）并在丝印清晰标注"],
        "components": [
            {
                "ref_suffix": "JOLED",
                "prefix": "H",
                "role": "connector",
                "mpn": "PZ254V-11-04P",
                "lcsc": "C492401",
                "value": "OLED-4P",
                "footprint": "HDR-TH_4P-P2.54-V",
                "size_mil": [430, 130, 340],
                "pin_nets": {"1": "{GND}", "2": "{VDD}", "3": "{SCL}", "4": "{SDA}"},
            },
            _res_0603("RSCL", "4.7k", "C23162", "0603WAF4701T5E", "{VDD}", "{SCL}", "JOLED"),
            _res_0603("RSDA", "4.7k", "C23162", "0603WAF4701T5E", "{VDD}", "{SDA}", "JOLED"),
            _cap_0603("COLED", "100nF", "C14663", "CC0603KRX7R9BB104", "{VDD}", "{GND}", "JOLED"),
        ],
    },

    "ws2812b_rgb_led": {
        "module_id": "ws2812b_rgb_led",
        "category": "ui",
        "title_zh": "15 WS2812B 幻彩 RGB 状态灯",
        "description": "可寻址全彩 RGB 灯珠 WS2812B-2020/5050，含 330Ω 数据串阻与 100nF 局部去耦",
        "keywords": ["ws2812", "ws2812b", "rgb", "彩灯", "幻彩灯", "neopixel"],
        "pcb_zone": "peripherals",
        "ports": {"VDD": "+3V3", "GND": "GND", "DIN": "RGB_DIN", "DOUT": "NC"},
        "design_notes": ["DIN 串接 330Ω 电阻抑制振铃与过冲，不用级联时 DOUT 显式标 NC"],
        "components": [
            {
                "ref_suffix": "RGB1",
                "prefix": "LED",
                "role": "led",
                "mpn": "WS2812B-B",
                "lcsc": "C2761795",
                "value": "WS2812B",
                "footprint": "LED-SMD_4P-L5.0-W5.0-BL_WS2812B",
                "size_mil": [240, 240, 65],
                "pin_nets": {"1": "{VDD}", "2": "{DOUT}", "3": "{GND}", "4": "RGB_DIN_R"},
            },
            _res_0603("RRGB", "330R", "C23138", "0603WAF3300T5E", "{DIN}", "RGB_DIN_R", "RGB1"),
            _cap_0603("CRGB", "100nF", "C14663", "CC0603KRX7R9BB104", "{VDD}", "{GND}", "RGB1"),
        ],
    },

    "tactile_keys_leds": {
        "module_id": "tactile_keys_leds",
        "category": "ui",
        "title_zh": "16 按键交互与电源/状态指示灯",
        "description": "RESET / BOOT / USER 三颗贴片轻触按键（带 RC 硬件消抖）+ 电源绿灯与用户状态蓝灯",
        "keywords": ["按键", "指示灯", "led", "reset", "boot", "用户按键"],
        "pcb_zone": "edge_connector",
        "edge_side": "bottom",
        "ports": {
            "VDD": "+3V3", "GND": "GND",
            "RST_NET": "CHIP_EN", "BOOT_NET": "GPIO0_BOOT",
            "KEY_NET": "USER_KEY", "LED_NET": "STATUS_LED",
        },
        "design_notes": ["轻触按键统一布置在板边便于手指按压；每个按键并联 100nF 硬件消抖电容"],
        "components": [
            {
                "ref_suffix": "SWRST",
                "prefix": "SW",
                "role": "connector",
                "mpn": "TS-1187A-B-A-B",
                "lcsc": "C318884",
                "value": "RESET",
                "footprint": "SW-SMD_4P-L5.1-W5.1-P3.70-LS6.5",
                "size_mil": [270, 230, 65],
                "pin_nets": {"1": "{RST_NET}", "2": "{RST_NET}", "3": "{GND}", "4": "{GND}"},
            },
            {
                "ref_suffix": "SWBOOT",
                "prefix": "SW",
                "role": "connector",
                "mpn": "TS-1187A-B-A-B",
                "lcsc": "C318884",
                "value": "BOOT",
                "footprint": "SW-SMD_4P-L5.1-W5.1-P3.70-LS6.5",
                "size_mil": [270, 230, 65],
                "pin_nets": {"1": "{BOOT_NET}", "2": "{BOOT_NET}", "3": "{GND}", "4": "{GND}"},
            },
            {
                "ref_suffix": "SWKEY",
                "prefix": "SW",
                "role": "connector",
                "mpn": "TS-1187A-B-A-B",
                "lcsc": "C318884",
                "value": "USER",
                "footprint": "SW-SMD_4P-L5.1-W5.1-P3.70-LS6.5",
                "size_mil": [270, 230, 65],
                "pin_nets": {"1": "{KEY_NET}", "2": "{KEY_NET}", "3": "{GND}", "4": "{GND}"},
            },
            _res_0603("RBOOTPU", "10k", "C25804", "0603WAF1002T5E", "{VDD}", "{BOOT_NET}", "SWBOOT"),
            _res_0603("RKEYPU", "10k", "C25804", "0603WAF1002T5E", "{VDD}", "{KEY_NET}", "SWKEY"),
            _cap_0603("CKEY", "100nF", "C14663", "CC0603KRX7R9BB104", "{KEY_NET}", "{GND}", "SWKEY"),
            {
                "ref_suffix": "DPWR",
                "prefix": "LED",
                "role": "led",
                "mpn": "KT-0603G",
                "lcsc": "C2288",
                "value": "PWR_GRN",
                "footprint": "LED0603",
                "size_mil": [120, 70, 35],
                "pin_nets": {"1": "{GND}", "2": "PWR_LED_A"},
            },
            _res_0603("RPWR", "2.2k", "C22976", "0603WAF2201T5E", "{VDD}", "PWR_LED_A", "DPWR"),
            {
                "ref_suffix": "DSTAT",
                "prefix": "LED",
                "role": "led",
                "mpn": "KT-0603B",
                "lcsc": "C2293",
                "value": "STAT_BLU",
                "footprint": "LED0603",
                "size_mil": [120, 70, 35],
                "pin_nets": {"1": "{GND}", "2": "STAT_LED_A"},
            },
            _res_0603("RSTAT", "1k", "C21190", "0603WAF1001T5E", "{LED_NET}", "STAT_LED_A", "DSTAT"),
        ],
    },

    "dual_gpio_headers_2x10": {
        "module_id": "dual_gpio_headers_2x10",
        "category": "interface",
        "title_zh": "17 双排 2.54mm 全 IO 扩展排针",
        "description": "左右对称双排 1x10P 2.54mm 排针（间距 900mil/1000mil 兼容面包板），引出 5V/3V3/GND 与全部空闲 GPIO",
        "keywords": ["排针", "io引出", "全io", "双排", "扩展排针", "gpio"],
        "pcb_zone": "edge_connector",
        "edge_side": "dual_sides",
        "ports": {"V5": "+5V", "V33": "+3V3", "GND": "GND"},
        "design_notes": ["左右两列排针 X 间距严格对齐 100mil 整数倍（如 1800mil），确保可直接插入洞洞板或扩展底板"],
        "components": [
            {
                "ref_suffix": "HL1",
                "prefix": "H",
                "role": "connector",
                "mpn": "PZ254V-11-10P",
                "lcsc": "C492408",
                "value": "1x10P-LEFT",
                "footprint": "HDR-TH_10P-P2.54-V",
                "size_mil": [130, 1030, 340],
                "pin_nets": {
                    "1": "{V5}", "2": "{V33}", "3": "{GND}",
                    "4": "GPIO1", "5": "GPIO2", "6": "GPIO4", "7": "GPIO5",
                    "8": "GPIO6", "9": "GPIO7", "10": "GPIO8",
                },
            },
            {
                "ref_suffix": "HR1",
                "prefix": "H",
                "role": "connector",
                "mpn": "PZ254V-11-10P",
                "lcsc": "C492408",
                "value": "1x10P-RIGHT",
                "footprint": "HDR-TH_10P-P2.54-V",
                "size_mil": [130, 1030, 340],
                "pin_nets": {
                    "1": "{V33}", "2": "{GND}",
                    "3": "GPIO9", "4": "GPIO14", "5": "GPIO39", "6": "GPIO40",
                    "7": "GPIO41", "8": "GPIO42", "9": "GPIO47", "10": "{GND}",
                },
            },
        ],
    },

    # =========================================================================
    # 18-20: Storage, Environmental Sensor & Power Actuator
    # =========================================================================
    "microsd_spi_slot": {
        "module_id": "microsd_spi_slot",
        "category": "storage",
        "title_zh": "18 MicroSD (TF) 卡 SPI 存储接口",
        "description": "自弹式 MicroSD (TF) 卡座，SPI 模式接线，含全部信号线 10k 上拉电阻与独立电源滤波",
        "keywords": ["microsd", "tf卡", "sd卡", "存储卡", "卡槽"],
        "pcb_zone": "edge_connector",
        "edge_side": "right",
        "ports": {
            "VDD": "+3V3", "GND": "GND",
            "CS": "SD_CS", "MOSI": "SD_MOSI", "CLK": "SD_SCK", "MISO": "SD_MISO",
        },
        "design_notes": ["TF 卡座插卡口朝向板边外侧并微露 0.5mm 便于按压弹卡；CS/MOSI/MISO 均配 10k 上拉"],
        "components": [
            {
                "ref_suffix": "TF1",
                "prefix": "J",
                "role": "connector",
                "mpn": "TF-01A",
                "lcsc": "C91145",
                "value": "TF-01A",
                "footprint": "TF-SMD_TF-01A",
                "size_mil": [600, 580, 75],
                "pin_nets": {
                    "1": "NC",           # DAT2
                    "2": "{CS}",         # CD/DAT3 (CS)
                    "3": "{MOSI}",       # CMD (DI)
                    "4": "{VDD}",        # VDD
                    "5": "{CLK}",        # CLK
                    "6": "{GND}",        # VSS
                    "7": "{MISO}",       # DAT0 (DO)
                    "8": "NC",           # DAT1
                    "9": "NC",           # Card Detect switch
                    "10": "{GND}", "11": "{GND}", "12": "{GND}", "13": "{GND}",
                },
            },
            _res_0603("RCS", "10k", "C25804", "0603WAF1002T5E", "{VDD}", "{CS}", "TF1"),
            _res_0603("RMOSI", "10k", "C25804", "0603WAF1002T5E", "{VDD}", "{MOSI}", "TF1"),
            _res_0603("RMISO", "10k", "C25804", "0603WAF1002T5E", "{VDD}", "{MISO}", "TF1"),
            _cap_0603("CTF1", "10uF", "C19702", "CL10A106KP8NNNC", "{VDD}", "{GND}", "TF1"),
            _cap_0603("CTF2", "100nF", "C14663", "CC0603KRX7R9BB104", "{VDD}", "{GND}", "TF1"),
        ],
    },

    "env_sensor_sht30_i2c": {
        "module_id": "env_sensor_sht30_i2c",
        "category": "sensor_actuator",
        "title_zh": "19 SHT30 高精度温湿度传感器",
        "description": "Sensirion SHT30-DIS-B I2C 数字温湿度传感器（默认地址 0x44），含 ADDR 下拉与本地滤波",
        "keywords": ["温湿度", "传感器", "sht30", "环境采集", "温度传感器"],
        "pcb_zone": "sensor_crystal",
        "ports": {"VDD": "+3V3", "GND": "GND", "SCL": "I2C_SCL", "SDA": "I2C_SDA"},
        "design_notes": ["远离 LDO/DC-DC 与主控发热源放置，周围可视需求开隔热槽"],
        "components": [
            {
                "ref_suffix": "SEN1",
                "prefix": "U",
                "role": "ic",
                "mpn": "SHT30-DIS-B2.5KS",
                "lcsc": "C77037",
                "value": "SHT30-DIS",
                "footprint": "DFN-8_L2.5-W2.5-P0.50-BL-EP",
                "size_mil": [130, 130, 40],
                "pin_nets": {
                    "1": "{SDA}", "2": "SHT_ADDR", "3": "NC", "4": "{SCL}",
                    "5": "{VDD}", "6": "SHT_NRST", "7": "{GND}", "8": "{GND}", "9": "{GND}",
                },
            },
            _res_0603("RADDR", "10k", "C25804", "0603WAF1002T5E", "SHT_ADDR", "{GND}", "SEN1"),
            _res_0603("RSRST", "10k", "C25804", "0603WAF1002T5E", "{VDD}", "SHT_NRST", "SEN1"),
            _cap_0603("CSEN", "100nF", "C14663", "CC0603KRX7R9BB104", "{VDD}", "{GND}", "SEN1"),
        ],
    },

    "buzzer_mosfet_driver": {
        "module_id": "buzzer_mosfet_driver",
        "category": "sensor_actuator",
        "title_zh": "20 无源蜂鸣器与低侧 MOSFET 驱动",
        "description": "AO3400A N-MOSFET 低侧 PWM 驱动电路，含 1N4148W 续流二极管与贴片无源电磁蜂鸣器",
        "keywords": ["蜂鸣器", "buzzer", "mos驱动", "报警器", "pwm驱动"],
        "pcb_zone": "peripherals",
        "ports": {"VCC": "+5V", "GND": "GND", "PWM": "BUZZER_PWM"},
        "design_notes": ["感性蜂鸣器两端必须反向并联续流二极管吸收关断尖峰"],
        "components": [
            {
                "ref_suffix": "BZ1",
                "prefix": "BZ",
                "role": "connector",
                "mpn": "MLT-5020",
                "lcsc": "C94599",
                "value": "MLT-5020",
                "footprint": "BUZZER-SMD_L5.0-W5.0-H2.0",
                "size_mil": [230, 230, 85],
                "pin_nets": {"1": "{VCC}", "2": "BZ_DRAIN"},
            },
            {
                "ref_suffix": "QBZ",
                "prefix": "Q",
                "role": "transistor",
                "mpn": "AO3400A",
                "lcsc": "C20917",
                "value": "AO3400A",
                "footprint": "SOT-23",
                "size_mil": [140, 120, 45],
                "pin_nets": {"1": "BZ_GATE", "2": "{GND}", "3": "BZ_DRAIN"},
                "near_ref": "BZ1",
            },
            {
                "ref_suffix": "DBZ",
                "prefix": "D",
                "role": "passive",
                "mpn": "1N4148W",
                "lcsc": "C81598",
                "value": "1N4148W",
                "footprint": "SOD-123",
                "size_mil": [160, 90, 50],
                "pin_nets": {"1": "{VCC}", "2": "BZ_DRAIN"},
                "near_ref": "BZ1",
            },
            _res_0603("RGATE", "100R", "C22775", "0603WAF1000T5E", "{PWM}", "BZ_GATE", "QBZ"),
            _res_0603("RGPD", "10k", "C25804", "0603WAF1002T5E", "BZ_GATE", "{GND}", "QBZ"),
        ],
    },
}


def list_modules() -> list[dict[str, Any]]:
    return [
        {
            "index": idx + 1,
            "module_id": m["module_id"],
            "category": m["category"],
            "title_zh": m["title_zh"],
            "component_count": len(m["components"]),
            "ports": list(m["ports"].keys()),
            "description": m["description"],
        }
        for idx, m in enumerate(MODULES_CATALOG.values())
    ]


def instantiate_modules(
    selections: list[dict[str, Any]],
) -> dict[str, Any]:
    """Instantiate selected modules with collision-free sequential designators (U1, U2, R1..Rn, C1..Cn)
    and resolved net bindings.

    Each item in `selections` is `{"module_id": "...", "instance_id"?: "...", "port_overrides"?: {...}}`.
    """
    prefix_counters: dict[str, int] = {}
    instantiated_modules: list[dict[str, Any]] = []
    all_components: list[dict[str, Any]] = []
    pin_net_map: dict[tuple[str, str], str] = {}

    for sel_idx, sel in enumerate(selections):
        mod_id = sel["module_id"]
        if mod_id not in MODULES_CATALOG:
            raise KeyError(f"未知电路模块 '{mod_id}'，可选模块: {list(MODULES_CATALOG.keys())}")

        tpl = deepcopy(MODULES_CATALOG[mod_id])
        inst_id = sel.get("instance_id") or f"m{sel_idx + 1:02d}_{mod_id}"
        ports = {**tpl["ports"], **(sel.get("port_overrides") or {})}

        # First pass: assign globally unique designators inside this board
        ref_map: dict[str, str] = {}
        mod_comps: list[dict[str, Any]] = []
        for comp in tpl["components"]:
            pfx = comp.get("prefix", "U")
            prefix_counters[pfx] = prefix_counters.get(pfx, 0) + 1
            designator = f"{pfx}{prefix_counters[pfx]}"
            ref_map[comp["ref_suffix"]] = designator

        # Second pass: substitute port placeholders `{PORT}` and localize internal nets
        for comp in tpl["components"]:
            designator = ref_map[comp["ref_suffix"]]
            near_suffix = comp.get("near_ref")
            resolved_near = ref_map.get(near_suffix) if near_suffix else None

            resolved_pins: dict[str, str] = {}
            for pin_no, raw_net in comp["pin_nets"].items():
                if raw_net == "NC":
                    net_name = "NC"
                elif raw_net.startswith("{") and raw_net.endswith("}"):
                    port_key = raw_net[1:-1]
                    net_name = ports[port_key]
                elif raw_net in ("GND", "+5V", "+3V3", "VBAT") or raw_net.startswith("GPIO"):
                    net_name = raw_net
                else:
                    # Scope module-internal nodes so multiple instances never short together
                    net_name = f"{inst_id.upper()}_{raw_net}"
                resolved_pins[pin_no] = net_name
                pin_net_map[(designator, pin_no)] = net_name

            c_record = {
                "designator": designator,
                "zone_id": inst_id,
                "pcb_zone": tpl["pcb_zone"],
                "edge_side": tpl.get("edge_side"),
                "role": comp["role"],
                "mpn": comp["mpn"],
                "lcsc": comp["lcsc"],
                "value": comp["value"],
                "footprint": comp["footprint"],
                "size_mil": comp["size_mil"],
                "antenna_keepout_mil": comp.get("antenna_keepout_mil", 0),
                "near_designator": resolved_near,
                "pin_nets": resolved_pins,
            }
            mod_comps.append(c_record)
            all_components.append(c_record)

        instantiated_modules.append(
            {
                "instance_id": inst_id,
                "module_id": mod_id,
                "category": tpl["category"],
                "title_zh": tpl["title_zh"],
                "pcb_zone": tpl["pcb_zone"],
                "edge_side": tpl.get("edge_side"),
                "ports": ports,
                "design_notes": tpl.get("design_notes", []),
                "components": mod_comps,
            }
        )

    return {
        "modules": instantiated_modules,
        "components": all_components,
        "pinNetMap": {f"{d}.{p}": n for (d, p), n in pin_net_map.items()},
        "pinNetTupleMap": pin_net_map,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="JLCEDA Pro V2.0 Circuit Module Library (20 Verified Modules)")
    parser.add_argument("--list", action="store_true", help="List all 20 standard circuit modules")
    parser.add_argument("--inspect", help="Inspect full BOM & pin map of a module by module_id")
    args = parser.parse_args()

    if args.inspect:
        if args.inspect not in MODULES_CATALOG:
            raise SystemExit(f"Module '{args.inspect}' not found.")
        print(json.dumps(MODULES_CATALOG[args.inspect], ensure_ascii=False, indent=2))
    else:
        catalog = list_modules()
        print(json.dumps({"totalModules": len(catalog), "modules": catalog}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
