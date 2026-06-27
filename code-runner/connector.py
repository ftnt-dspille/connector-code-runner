from connectors.core.connector import Connector, get_logger, ConnectorError
from .operations import operations, check_health

logger = get_logger('code-runner')


class CodeRunner(Connector):
    def execute(self, config, operation, params, **kwargs):
        logger.info('In execute() Operation:[{}]'.format(operation))
        op = operations.get(operation, None)
        if not op:
            logger.error('Unsupported operation [{}]'.format(operation))
            raise ConnectorError('Unsupported operation: {}'.format(operation))
        return op(config, params)

    def check_health(self, config):
        return check_health(config)
