import cv2

source = r"C:\Users\Vijay\atendance\app\test\test.mp4"
print("Attempting to open source:", source)

cap = cv2.VideoCapture(source, cv2.CAP_FFMPEG)  # force FFMPEG
print("cap object created")
print("isOpened:", cap.isOpened())

if cap.isOpened():
    print("Video opened successfully")
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        # Example: just show frame shape
        print("Read frame:", frame.shape)
else:
    print("Failed to open video file")