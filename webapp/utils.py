import requests
def send_otp_sms(to_number, otp):
    print(f"Sending OTP to {to_number}")

    url = "https://www.fast2sms.com/dev/bulkV2"
    payload = {
        'message': f'Hi Customer Wellcome to Botlyticx Registration your OTP is : {otp} Donot Share the otp ',
        'language': 'english',
        'route': 'q',
        'numbers': to_number
    }
    headers = {
        'authorization': 'e8T63Eip7YkoPMqnbNaaKAoqoXoiPs9Zf84xAO2TXcupcBukjo7iWtsPHzr5',
        'Content-Type': 'application/x-www-form-urlencoded'
    }

    response = requests.post(url, data=payload, headers=headers)
    print(response.json())