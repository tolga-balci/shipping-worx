# Data Grain

## Historic Datat
- One row represents shipment details per item per purchase order.
    - Purchase Order Number
    - Shipment Key
    - Container ID
- Multiple rows can belong to one shipment
- Booked Units <> Shipped Units
- Data includes multiple time stamps (Published, Updated, EDI315)

## Core Entities for Historic Data

- Purchase Order
    - Purchase Order Number
    - Item Number
    - Color Code
    - Size Code
    - Units Ordered

- Shipment
    - Est Cargo Receipt Date from Booking
    - Cargo Receipt Date
    - Cargo Receipt Updated Date
    - Carrier SO Request Date
    - Carrier SO Release Date
    - Shipped Units
    - Shipped Volume
    - Shipped weight
    - Shipment Key
    - Shipment Status
    - Shipment Freight Type
    - Shipment Mode


- Booking
    - Booking Vendor Name
    - Booking SubVendor Name
    - Booking Key
    - Booking Freight Type
    - Booking Ship Mode
    - Booked Units
    - Booked Volume
    - Booked Weight
    - Booking Status
    - Booking Created Date
    - Booking Sent Date
    - Minimum Booking sent
    - Maximum Booking sent
    - Booking Confirm Date
    - First Ship Date
    - Last Ship Date
    - CY Cut Off Date
    - Feeder Load Port
    - Feeder Origin ETD

- Container
    - Container ID

- Vendor
    - Vendor Name

- Customer
    - Company Name

- Carrier
    - Mother Carrier Code
    - Mother Carrier Name
    - Mother Vessel Name
    - Mother Voyage No
    - Transshipment Port
    - Published Mother ETD
    - Updated Mother ETD
    - EDI315 Mother ETD
    - Discharge Port
    - Published Discharge Date
    - Updated Discharge Date
    - EDI315 Discharge Date
    - Final Destination
    - Published Destination Date
    - Updated Destination Date
    - EDI315 Destination Date

- Document
    - PSA Date
    - ISF Cutoff Date
    - Master BL
    - House BL
    - Carrier BL Released Date
    - Commercial Invoice Number
    - Vendor Document Submission Date
    - Forwarder Receipt No
    - FCR Released Date
    - SA Sent Date
    - Document Scanned Date

- Office Code

## Columns in the Daily Excel Files

### Ocean Shipments
- Pozisyon No
- Yük No
- İş Tipi
- Operasyon Grup Kodu
- Operasyon Şube Kodu
- Pazarlama Temsilcisi Adı
- Müşteri Temsilcisi Adı
- Master BL No
- Hat Rezervasyon Numarası
- Hat Adı
- Yükleme Gemisi
- Sefer No
- Karşı Pozisyon No
- Açılış Tarihi
- Muhtemel Kalkış Tarihi
- Kalkış Tarihi
- Fatura Kesilen Firma Adı
- Gönderıcı
- Müşteri Adı
- Alıcı
- Yurt İçi Gemi Acentesi
- Yurt Dışı Acente
- Yükleme Limanı
- Varış Limanı
- Varış Yeri
- Varış Ülkesi
- 20' K.Ad.
- 40' K.Ad.
- TEU
- Konteyner Tipi
- Durum Adı
- Konşimento Tipi
- Konşimento Adet/Suret

### Air Shipments

- Pozisyon No
- Yük No
- İş Tipi
- Operasyon Grup Kodu
- Operasyon Şube Kodu
- Pazarlama Temsilcisi Adı
- Müşteri Temsilcisi Adı
- Master AWB No
- Havayolu Firması
- Sefer No
- Karşı Pozisyon No
- Karşı Yük Numarazı
- Açılış Tarihi
- Sefer Tarihi
- Varış Tarihi
- Fatura Kesilen Firma Adı
- Müşteri Adı
- Alıcı
- Yurt Dışı Acente
- Çıkış Limanı
- Varış Limanı
- Durum Adı

## Column Mappings Historic: Ocean Daily Excel File: Air Daily Excel File

> "Not available" fields are left blank.

- office_code
- company_id: **historic data has ID, Excel file has ALICI field as name**
- purchase_order_number
- item_number
- color_code
- size_code
- first_ship_date
- last_ship_date
- units_ordered
- vendor_name: FATURA KESILEN FIRMA ADI: FATURA KESILEN FIRMA ADI
- booking_vendor_name: GONDERICI: GONDERICI
- booking_subvendor_name: MUSTERI ADI: MUSTERI ADI
- booking_key
- booking_freight_type
- booking_ship_mode
- booked_units
- booked_volume
- booked_weight
- booking_status
- booking_created_date
- booking_sent_date
- minimum_booking_sent
- maximum_booking_sent
- booking_confirm_date
- est_cargo_receipt_date_from_booking
- carrier_so_request_date
- carrier_so_release_date
- shipped_units
- shipped_volume
- shipped_weight
- shipment_key: KARSI POZISYON NO: KARI YK. NUMARASI
- shipment_status
- shipment_freight_type
- shipment_mode
- cy_cut_off_date
- feeder_load_port: YUKLEME LIMANI: CIKIS LIMANI
- feeder_origin_etd: KALKIS TARIHI:
- mother_carrier_code
- mother_carrier_name: HAT ADI: HAVAYOLU FIR.
- mother_vessel_name: YUKLEME GEMISI:
- mother_voyage_no: SEFER NO: SEFER NO
- transshipment_port
- published_mother_etd
- updated_mother_etd
- edi315_mother_etd
- discharge_port: VARIS LIMANI
- published_discharge_date
- updated_discharge_date
- edi315_discharge_date
- final_destination: NIHAI VARIS YERI:
- published_destination_date
- updated_destination_date
- edi315_destination_date
- psa_date
- isf_cutoff_date
- master_bl: MB/L NO: MAWB NO:
- house_bl
- carrier_bl_released_date
- container_id
- container_type: KONTEYNER TIPI:
- commercial_invoice_number
- vendor_document_submission_date
- forwarder_receipt_no
- fcr_released_date
- sa_sent_date
- document_scanned_date
- serial_no
- 20_ft_container: 20' K.AD.:
- 40_ft_container: 40' K.AD.:
- : POZ.NO: POZ.NO
- : YUK NO: YUK NO
- : IS TIPI: IS TIPI
- : OPERASYON GRUP KODU: OPERASYON GRUP KODU
- : OPERASYON SUBE KODU: OPERASYON SUBE KODU
- : PAZARLAMA TEMSILCISI ADI: PAZARLAMA TEMSILCISI ADI
- : MUSTERI TEMSILCISI ADI: MUSTERI TEMSILCISI ADI
- : HAT REZERVASYON NUMARASI:
- : AC.TRH.: AC.TRH.
- : MUH. KALKIS TARIHI:
- : YURT ICI GEMI ACENTESI:
- : YURT DISI ACENTE: Y.DISI ACENTE
- : VARIS ULKESI:
- : DURUM ADI: DURUM ADI
- : KONSIMENTO TIPI
- : KONSIMENTO ADET/SURET
- : : VARIS TARIHI

## Week 1 Observations
- Historic dataset contains multi-region shipment flows.
- Shipment-level aggregration is required to avoid double counting.
- Booked vs shipped differences reflect real execution.
