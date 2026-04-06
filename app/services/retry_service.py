class RetryService:

    def __init__(self):
        self.retry_store = {}

    def should_retry(self, key, max_retry):
        count = self.retry_store.get(key, 0)

        if count < max_retry:
            self.retry_store[key] = count + 1
            return True

        return False