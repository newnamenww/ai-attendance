class Communicator:
    """Base communicator class"""

    def send(self, payload):
        raise NotImplementedError


class LocalCommunicator(Communicator):
    """Send data to local HRMS system"""

    def send(self, payload):
        print("Sending to local system:", payload)


class CloudCommunicator(Communicator):
    """Send data to cloud API"""

    def send(self, payload):
        print("Sending to cloud:", payload)
