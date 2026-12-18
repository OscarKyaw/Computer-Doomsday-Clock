import psutil, requests, json, re, time, csv, os, logging
from datetime import datetime
from windows_toasts import Toast, WindowsToaster

field_names = None # Field names for CSV
sensors_to_find = None # Sensors to filter from LibreHardwareMonitor for
thresholds = None # Thresholds for checking hardware limits
error_occurred = False # Flag for if any errors occurred while running, for notification purposes
toaster = WindowsToaster("Computer Doomsday Clock") # Used to give the user toast notifications

# Finds the field and sensor names + thresholds you want from config file, adjust said file as needed (like if you change your hardware or something)
def load_config():
    global field_names
    global sensors_to_find
    global thresholds
    global error_occurred

    # Gets the absolute path of this file in order to look for config file, it should be in the same folder
    file_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
    
    try:
        with open(file_path, "r") as file:
            config = json.load(file)

        field_names = config["field_names"] 
        sensors_to_find = config["sensors_to_find"] 
        thresholds = config.get("thresholds", {})

        return config
    except FileNotFoundError:
        logging.error("Config file not found")
        error_occurred = True
        return None
    except json.JSONDecodeError:
        logging.error("Config file was invalid")
        error_occurred = True
        return None
    except OSError:
        logging.error("Unable to read config file")
        error_occurred = True
        return None


url = "http://localhost:8085/data.json"

# Get the json file from LibreHardware for reading
def get_data():
    global error_occurred
    
    try:
        lhm_request = requests.get(url, timeout=5)
        lhm_request.raise_for_status()
        lhm_data = lhm_request.json()
        return lhm_data
    except requests.exceptions.JSONDecodeError:
        logging.error("LHM returned an invalid JSON")
        error_occurred = True
        return None
    except requests.exceptions.RequestException:
        logging.error("Unable to get LHM data")
        error_occurred = True
        return None

# Sensor finding function from LibreHardware GitHub's TestScripts/basicrest.py, unchanged: 
# https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/blob/master/LibreHardwareMonitor.Windows.Forms/TestScripts/basicrest.py
def find_sensors(node):
	sensors = {}

	if len(node["Children"]) > 0:
		for child in node["Children"]:
			sensors.update(find_sensors(child))
	else:
		if "Type" in node:
			sensors[node["SensorId"]] = node

	return sensors

# Get the actual number out of the value from the JSONs without units
def extract_number(value):
    if value is None:
        return None

    match = re.search(r"-?\d+(?:\.\d+)?", str(value))

    if match:
        return float(match.group())

    return None

# Filter out sensor dictionary from LHM based on what we want from config file
def filter_lhm_sensors(sensors):
    collected_data = {}

    for field_name, configs in sensors_to_find.items():
        sensor_text = configs.get("Text")
        sensor_type = configs.get("Type")

        value = None

        for sensor in sensors.values():
              if (sensor.get("Text") == sensor_text and sensor.get("Type") == sensor_type):
                    value = extract_number(sensor.get("RawValue"))

                    # Validate the number
                    if value is not None and value < 0:
                        value = None
                    # Break lets me get the first match (VRAM) from LHM without accidentally matching with anything else (RAM),
                    # I sure hope this is consistent on other computers or that's a big problem
                    break
        collected_data[field_name] = value

    # Check for missing data
    missing_fields = []
    for field, value in collected_data.items():
        if value is None:
            missing_fields.append(field)

    if missing_fields:
        logging.warning("LHM readings unavailable for field(s): %s", missing_fields)
        
    return collected_data


# Collects metrics from psutil
def get_psutil_sensors():
    collected_data = {}

    try:
        collected_data["RAM_Usage_%"] = psutil.virtual_memory().percent
    except (psutil.Error, OSError):
        collected_data["RAM_Usage_%"] = None
    
    try:
        collected_data["Swap_Usage_%"] = psutil.swap_memory().percent
    except (psutil.Error, OSError):
        collected_data["Swap_Usage_%"] = None

    # Start measuring network metrics over 1 second and calculate
    try:
        network_start = psutil.net_io_counters()

        start_time = time.perf_counter()
        
        time.sleep(1)

        network_end  = psutil.net_io_counters()

        time_taken = time.perf_counter() - start_time

        if network_start is not None and network_end is not None:
            if network_end.bytes_sent >= network_start.bytes_sent:
                collected_data["Network_Upload_B/s"] = ((network_end.bytes_sent - network_start.bytes_sent) / time_taken)
            else:
                collected_data["Network_Upload_B/s"] = None

            if network_end.bytes_recv >= network_start.bytes_recv:
                collected_data["Network_Download_B/s"] = ((network_end.bytes_recv - network_start.bytes_recv) / time_taken)
            else:
                collected_data["Network_Download_B/s"] = None

            if network_end.errin >= network_start.errin:
                collected_data["Network_Errors_In"] = network_end.errin - network_start.errin
            else:
                collected_data["Network_Errors_In"] = None

            if network_end.errout >= network_start.errout:
                collected_data["Network_Errors_Out"] = network_end.errout - network_start.errout
            else:
                collected_data["Network_Errors_Out"] = None     

            if network_end.dropin >= network_start.dropin:
                collected_data["Packets_Dropped_In"] = network_end.dropin - network_start.dropin
            else:
                collected_data["Packets_Dropped_In"] = None

            if network_end.dropout >= network_start.dropout:
                collected_data["Packets_Dropped_Out"] = network_end.dropout - network_start.dropout
            else:
                collected_data["Packets_Dropped_Out"] = None
        else:
            collected_data["Network_Upload_B/s"] = None
            collected_data["Network_Download_B/s"] = None
            collected_data["Network_Errors_In"] = None
            collected_data["Network_Errors_Out"] = None
            collected_data["Packets_Dropped_In"] = None
            collected_data["Packets_Dropped_Out"] = None

    except (psutil.Error, OSError):
        collected_data["Network_Upload_B/s"] = None
        collected_data["Network_Download_B/s"] = None
        collected_data["Network_Errors_In"] = None
        collected_data["Network_Errors_Out"] = None
        collected_data["Packets_Dropped_In"] = None
        collected_data["Packets_Dropped_Out"] = None

    # Check for missing data
    missing_fields = []
    for field, value in collected_data.items():
        if value is None:
            missing_fields.append(field)

    if missing_fields:
        logging.warning("psutil readings unavailable for field(s): %s", missing_fields)

    return collected_data

# Puts LHM and psutil's data together into one dictionary 
def get_combined_data():
    collected_data = {}

    lhm_data = get_data()
    psutil_data = get_psutil_sensors()

    if lhm_data is not None:
        sensors = find_sensors(lhm_data)
        collected_data = filter_lhm_sensors(sensors)

    if psutil_data is not None:
        collected_data.update(psutil_data)

    return collected_data

# Writes given dictionary to the day's CSV, makes it if it doesn't exist yet
# BE AWARE THAT THIS WRITES TO YOUR LOCAL DOCUMENTS FOLDER (\Users\<user>\Documents\HardwareLogs), NOT ONEDRIVE'S DOCUMENTS FOLDER
def write_csv(collected_data):
    timestamp = datetime.now()

    collected_data["Timestamp"] = timestamp.strftime("%Y-%m-%d %H:%M:%S")

    folder = os.path.expanduser("~\\Documents\\HardwareLogs")

    file_name = timestamp.strftime("%Y-%m-%d") + ".csv"

    file_path = os.path.join(folder, file_name)

    try:
        os.makedirs(folder, exist_ok=True)

        file_exists = os.path.isfile(file_path)

        with open (file_path, "a", newline="") as csv_file:
            writer = csv.DictWriter(csv_file, fieldnames=field_names)

            if not file_exists or os.path.getsize(file_path) == 0:
                writer.writeheader()
            
            writer.writerow(collected_data)
        return True
    except (OSError, csv.Error):
        logging.error("Failed to write to CSV")
        global error_occurred
        error_occurred = True
        return False

# Sets up the day's logging TXT to be written to
def begin_logging():
    timestamp = datetime.now().strftime("%Y-%m-%d")
    
    folder = os.path.expanduser("~\\Documents\\HardwareLogs")

    file_name = timestamp + ".txt"

    file_path = os.path.join(folder, file_name)

    try:
        os.makedirs(folder, exist_ok=True)

        logging.basicConfig(
            filename=file_path,
            filemode="a",
            level=logging.INFO,
            format="%(asctime)s - %(levelname)s - %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
            encoding="utf-8"
        )

        return True
    except OSError:
        global error_occurred
        error_occurred = True
        return False

# Gives the user a toast notification if there's an error or threshold warning that needs to be addressed
def toast_notify(subject, message):
    toast = Toast()
    toast.text_fields = [subject, message]
    toaster.show_toast(toast)

# Checks the data given against config's thresholds to see if any warnings need to be sent
def check_thresholds(collected_data):
    # Flag for if we have any of issues of these levels
    critical_issues = False
    warning_issues = False

    for field_name, threshold in thresholds.items():
        value = collected_data.get(field_name)

        if value is None:
            continue # Skip any values that don't need to be checked against a threshold

        warning_threshold = threshold.get("warning")
        critical_threshold = threshold.get("critical")

        # Critical takes more precedence so check it first
        if critical_threshold is not None and value >= critical_threshold:
            logging.critical("%s EXCEEDED CRITICAL THRESHOLD: %s (limit: %s)", field_name, value, critical_threshold)
            critical_issues = True

        elif warning_threshold is not None and value >= warning_threshold:
            logging.warning("%s exceeded warning threshold: %s (limit: %s)", field_name, value, warning_threshold)
            warning_issues = True

    # Notify user if anything exceeded limits
    if critical_issues or warning_issues:
        if critical_issues:
            toast_notify("COMPUTER DOOMSDAY CRITICAL WARNING", "A CRITICAL THRESHOLD HAS BEEN EXCEEDED, CHECK IMMEDIATELY!")
        elif warning_issues:
            toast_notify("Computer Doomsday Warning", "A warning threshold has been exceeded, please check.")

# Main function to run everything
def main():
    global error_occurred
    begin_logging()

    if not load_config():
        logging.critical("Program can't start without valid config file, exiting")
        error_occurred = True
        toast_notify("Computer Doomsday Clock Error", "An error occurred while loading config file, please check current logs.")
        return
    
    logging.info("Collecting data")
    collected_data = get_combined_data()

    logging.info("Checking data with thresholds")
    check_thresholds(collected_data)

    if write_csv(collected_data):
        logging.info("CSV written to successfully")

    # Notify user if an error occurred
    if error_occurred:
        toast_notify("Computer Doomsday Clock Error", "An error occurred during collection, please check current logs.")

    logging.info("Collection finished")

if __name__ == "__main__":
    main()