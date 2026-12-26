import logging


class Agent:
    """Identify each agent in standard Python logs."""

    name = "Agent"

    def log(self, message: str) -> None:
        logging.getLogger(type(self).__module__).info("[%s] %s", self.name, message)
