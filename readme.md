# Gen3 Electronics Net List Cross Reference 

## TLDR 

If you just want the cross-reference:

1. Download the files
2. Dive down into the sub directories
3. The final directory has a Cross_Reference.xlsx file - Open it and look for red.  

## The Problem

Nets are inconsistent across board revisions. The net names chosen for the first version of these boards were tied to their function at the time, but as the Gen3 electronic platform has been reused to develop new devices, we are locked into board-to-board (B2B) connection names that often do not apply to the new devices.  

Because of this, we try to avoid using these pre-named pins when developing new devices on the Gen3 platform, even if the pin is unused. When a pin is used on a new device, we often only rename it on the new schematic. For example, the current processor board may call a connection `T36-DCM-ISENSE` while a device-specific board calls the same connection `T36-STP2-FLAG`. This creates confusion and inconsistency.  

Complicating matters further, the most recent processor board revision changed which IO expander pins certain nets land on without notice to firmware developers. For example, a net once controlled by IO expander 0 pin 7 on Rev B4 is now controlled by IO expander 0 pin 10. This forces firmware to identify the board revision at runtime in order to initialize the system correctly.  

The problem is made worse because board revision values are stored in FRAM, but the power pin for the FRAM modules was also moved. This means that in order to determine the board revision, firmware must now try powering the FRAM from two possible pins.  We will be correcting this in Processor Rev **C4**

As a result, we need a reliable way to cross reference nets across board revisions in order to write backwards-compatible firmware. The first step to doing this was identifying differences between board revisions and devices.  This document outlines how I did that, because I know that I will forget between now and when I need to do this again. 

## Identifying Differences and Conflicts Across Board Types, Board Revs, and Devices

![image-20250929142416009](C:\Users\email\AppData\Roaming\Typora\typora-user-images\image-20250929142416009.png)
The easiest way I found to compare J1 and J2 connections, as well as system resources connected to certain nets was to:

1. Export Schematic Net Lists from Altium

2. Name those files according to board type and revision

3. Run a python script to parse each net list to csv using arguments that specify the schematic nodes I am interested in parsing:
   ```
   //This command specifies that I want to know about the connections to J1 J2 the teensy P4 P5 P6 P7 and IO expanders U24 and U27 
   python altium_netlist_to_csv.py processor_c3.net -o ./net_to_csv_output/processor_c3.csv --connectors J1 J2 P4 P5 P6 P7 U24 U27
   
   python altium_netlist_to_csv.py processor_b2.net -o ./net_to_csv_output/processor_b2.csv --connectors J1 J2 P4 P5 P6 P7 U8
   
   python altium_netlist_to_csv.py droc_c3.net -o ./net_to_csv_output/droc_c3.csv --connectors J1 J2 U3
   
   python altium_netlist_to_csv.py connector_c2.net -o ./net_to_csv_output/connector_c2.csv --connectors J1 J2
   
   python altium_netlist_to_csv.py connector_d3.net -o ./net_to_csv_output/connector_d3.csv --connectors J1 J2
   
   python altium_netlist_to_csv.py connector_e2.net -o ./net_to_csv_output/connector_e2.csv --connectors J1 J2
   
   python altium_netlist_to_csv.py driver_c1.net -o ./net_to_csv_output/driver_c1.csv --connectors J1 J2
   
   python altium_netlist_to_csv.py driver_d2.net -o ./net_to_csv_output/driver_d2.csv --connectors J1 J2
   
   python altium_netlist_to_csv.py driver_e1.net -o ./net_to_csv_output/driver_e1.csv --connectors J1 J2
   
   python altium_netlist_to_csv.py driver2_a0.net -o ./net_to_csv_output/driver2_a0.csv --connectors J1 J2
   ```

4. This generates a folder named /net_to_csv_output where all of the outputs end up. The csv files have the following columns: 
   **Schematic Node Name** - Name of the schematic node from the Altium net list export
   **Schematic Node Pin** - Schematic node pin from the Altium net list export
   **Label** - Schematic node label from the Altium net list export
   **Device** - Manually entered device that the signal comes from or goes to in firmware.  Teensy or IO Expander
   **Net ID Pin** - Pin that firmware uses to control the net. 

5. If you are doing this for the first time for a new board, you need to go down past the J1 and J2 entries and manually enter the device and the arduino pin mapping value for the pin.  
   ```J2,108,T36-STP1-STBY_,,
   /*
   Command for processor C3: 
   python altium_netlist_to_csv.py processor_c3.net -o ./net_to_csv_output/processor_c3.csv --connectors J1 J2 P4 P5 P6 P7 U24 U27
   I looked at the schematic and the teensy and IO Expander pins are on P4 P5 P6 P7 U24 U27 so I provide those arguments so that the parser script pulls any information in the exported net list and converts it to CSV. 
   */
   J2,109,T36-SPI2-CS_,,
   J2,110,GND,,
   P4,1,GND,,
   P4,2,T36-UART-RX1,T36,D0 //I go through all of these nets and add the device, and the software pin 
   P4,3,T36-UART-TX1,T36,D1
   P4,4,T36-VIOX-ON,T36,D2
   P4,5,T36-I2C2-SCL,T36,D3
   P4,6,T36-I2C2-SDA,T36,D4
   ...
   U27,1,FLOWMETER-ON,IOX1,2 //Here is an example of the IO Expander.
   U27,2,TILT-EN,IOX1,3
   U27,3,GND,,
   U27,4,VIOX,,
   U27,5,IOX1-5,IOX1,4
   ```

6. Once those are filled in, run ```add_resources_to_b2b.py```. This script runs through all of the labels and if a J1 or J2 board to board connector label matches another label that has a Device or a NetID Pin value, it adds those values to the corresponding J1 or J2 pin. 

7. Run ```cross_reference_all_boards.py``` this compares all board files and generates a Cross_Refernce.xlsx file that highlights any conflicts between board revs. The "Schematic Node" values are included for a reference, but they aren't very important when looking for conflicts. 

## Cross Reference Files:

### B2B_Connector_Cross_Ref  *(CSV: Board_To_Board_Connector_Revision_Cross_Reference.csv)*

**Purpose**
 Side-by-side view of J1/J2 pins across all boards/revs. Lets you see, per connector pin, what each board calls it (**Label**), which **Device** it connects to (e.g., `T36`, `IOX0`, `IOX1`), and which **Net ID Pin** firmware uses (`D0`, `D34`, `A10`, numeric, etc).

**What a row represents**
 A single connector **pin** on **J1** or **J2** (e.g., `J1, pin 12`).

**Columns**

- **Connector**: `J1` or `J2`.
- **Pin**: Physical pin number (cleaned from `34.0`→`34`).
- Then, **for each board**, three columns grouped by suffix:
  - `<Board | Label>`
  - `<Board | Device>`
  - `<Board | Net ID Pin>`

**How to read the highlighting**

- On any given row, if boards disagree within a group (e.g., two boards show different **Device** values), the **non-blank cells** for that group on that row are highlighted light red.
- This tells you exactly which boards differ for that pin (and on which field).

**Typical uses**

- Verify that a given connector pin has a consistent **Device** and **Net ID Pin** across all boards.
- Identify legacy naming mismatches in **Label** (cosmetic, but helps cleanup).
- Quickly spot pins that changed **Device** (e.g., moved from `IOX0` to `IOX1`) or **Net ID Pin** between revs.

------

### Net_Label_Cross_Ref  

(CSV: Cross_Reference_By_Label.csv)

**Purpose**
 Label-centric view covering **all nets** (including those **not** on J1/J2). For each net **Label**, see how every board maps it to **Device** and **Net ID Pin** (plus schematic node info for reference).

**What a row represents**
 A single net **Label** (e.g., `TILT_SPI0_CS`, `3P3V-ON`).

**Columns**

- **Label**
- Then, **for each board**, columns grouped in this order:
  - `<Board | Device>` — the device this label connects to (e.g., `T36`, `IOX0`, …)
  - `<Board | Net ID Pin>` — firmware pin token used for this label (e.g., `D2`, `A1`, `34`)
  - `<Board | Node>`, `<Board | Node Pin>` — **schematic** node name/pin(s). These are **reference-only**.

**About Node / Node Pin**
 These are straight from the schematic netlists and naturally vary by board/rev. We include them for traceability, but we **don’t treat differences here as conflicts**.

**How to read the highlighting**

- On any **Label** row, if boards disagree on **Device** or **Net ID Pin**, the **non-blank cells** in that group on that row are highlighted light red.
- We do **not** highlight Node/Node Pin differences.

**Typical uses**

- Find all boards that implement a given net and confirm they use the same **Device** and **Net ID Pin**.
- Catch nets that never touch the b2b connectors but still need consistent firmware routing.

------

### Net_Label_Conflicts  

*(CSV: Net_Label_Conflicts.csv)*

**Purpose**
 Label-level summary of where conflicts exist across boards/revs (independent of connector pins). Faster to scan than the full label matrix.

**What a row represents**
 A single **Label** (net name).

**Columns & meanings**

- **Label** — the net name being summarized.
- **Net ID Pin conflict** — `TRUE` if different boards use **different Net ID Pins** for this label.
- **Device conflict** — `TRUE` if different boards map this label to **different Devices**.
- **Files With Conflicts** — semicolon-separated list of board file names involved in any conflict on this row.
- **Device unique** — distinct non-blank **Device** values seen across boards (`;` separated).
- **Device present** — number of boards that provided a **Device** for this label.
- **Net ID Pin unique** — distinct **Net ID Pin** values seen (`;` separated).
- **Net ID Pin present** — number of boards that provided a **Net ID Pin** for this label.
- **Node unique / Node conflict / Node Pin conflict / Node present / Node Pin unique / Node Pin present** — schematic-level references. These often differ between schematics and are typically **not actionable** for firmware; included for traceability.

**How to read the highlighting**

- If **Device conflict** or **Net ID Pin conflict** is `TRUE`, the **Label** cell is highlighted (OR logic).
- Each conflict cell (**Device conflict**, **Net ID Pin conflict**) also turns red when `TRUE`.

**Typical uses**

- Jump straight to the nets that need firmware routing decisions or aliasing.
- Use **Files With Conflicts** to open only the CSVs that matter for a given discrepancy.

------

### B2B_Connector_Conflicts  

*(CSV: Board_To_Board_Connector_Conflicts.csv)*

**Purpose**
 Connector-pin level summary (J1/J2) flagging where boards disagree on **Label**, **Device**, or **Net ID Pin** for the same physical pin.

### B2B_Connector_Conflicts

*(CSV: `Board_To_Board_Connector_Conflicts.csv`)*

**Purpose**
 Connector-pin level summary for **J1/J2** showing where different boards/revisions disagree on the **Label**, **Device**, or **Net ID Pin** for the **same physical connector pin**.

**What a row represents**
 One physical **pin** on **J1** or **J2** (e.g., `J1, pin 12`). The row aggregates what each board/rev maps to that pin and reports where those mappings differ.

**Scope**
 Only nets that land on the **board-to-board connectors (J1/J2)** are included here. Nets that never touch J1/J2 are covered in **Net_Label_Cross_Ref** / **Net_Label_Conflicts**.

**Columns (and how they’re computed)**

- **Connector**
   Which connector the pin lives on: `J1` or `J2`. Derived from `Schematic Node Name`.
- **Pin**
   The physical pin number on that connector. Cleaned so numeric pins like `34.0` become `34`.
- **Label conflict**
   `TRUE` if boards use **more than one distinct non-blank** net **Label** on this same Connector+Pin.
   `FALSE` if all non-blank labels match (or there’s only one).
- **Device conflict**
   `TRUE` if boards map this Connector+Pin to **more than one distinct non-blank** **Device** (e.g., `T36`, `IOX0`, `IOX1`).
   `FALSE` if all non-blank devices match (or there’s only one).
- **Net ID Pin conflict**
   `TRUE` if boards use **more than one distinct non-blank** **Net ID Pin** token (e.g., `D0`, `D34`, `A10`, `14`).
   `FALSE` if all non-blank tokens match (or there’s only one).
- **Files With Conflicts**
   Semicolon-separated list of board files **participating in any conflict** on this row (label **or** device **or** Net ID Pin).
   Built as the union of boards involved in each conflict group.
- **Label unique**
   The **set** of distinct non-blank **Label** values seen for this Connector+Pin across all boards (semicolon-separated). Use this to see the competing names when `Label conflict` is `TRUE`.
- **Device unique**
   The **set** of distinct non-blank **Device** values across boards (semicolon-separated).
- **Device present**
   **How many boards** provided a non-blank **Device** value on this row. (Blanks are ignored.)
- **Net ID Pin present**
   **How many boards** provided a non-blank **Net ID Pin** on this row. (Blanks are ignored.)
- **Net ID Pin unique**
   The **set** of distinct non-blank **Net ID Pin** tokens across boards (semicolon-separated).

**How to read the highlighting**

- The conflict cells (**Label conflict**, **Device conflict**, **Net ID Pin conflict**) turn **light red** when they are `TRUE`.
- Use **Files With Conflicts** on the same row to jump straight to the board CSVs you need to inspect.

**How “per-board values” are chosen**
 In the underlying cross-reference, each board contributes **at most one** value per Connector+Pin per field (Label/Device/Net ID Pin). If multiple candidates exist within a single board for that same pin, the cross-ref takes the **first non-blank** encountered for that board/pin/field.

**How to read the highlighting**

- Each conflict column (**Label conflict**, **Device conflict**, **Net ID Pin conflict**) turns red on rows where that conflict is `TRUE`.

------

