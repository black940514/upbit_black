"""JSON line logger"""
import logging
import json
from datetime import datetime
from pathlib import Path


class CustomJsonFormatter(logging.Formatter):
    """Custom JSON formatter with additional fields"""

    def format(self, record):
        log_record = {
            'timestamp': datetime.utcnow().isoformat(),
            'level': record.levelname,
            'logger': record.name,
            'message': record.getMessage(),
        }
        if record.exc_info:
            log_record['exc_info'] = self.formatException(record.exc_info)
        if record.stack_info:
            log_record['stack_info'] = self.formatStack(record.stack_info)
        
        # Add extra fields from record
        if hasattr(record, '__dict__'):
            for key, value in record.__dict__.items():
                if key not in ['name', 'msg', 'args', 'created', 'filename', 'funcName', 
                               'levelname', 'levelno', 'lineno', 'module', 'msecs', 
                               'pathname', 'process', 'processName', 'relativeCreated', 
                               'thread', 'threadName', 'exc_info', 'exc_text', 'stack_info',
                               'message', 'asctime']:
                    log_record[key] = value
        
        return json.dumps(log_record, ensure_ascii=False)


def setup_json_logger(log_dir: str = "logs", log_file: str = "trading.log", log_level: str = "INFO"):
    """Setup JSON line logger"""
    log_path = Path(log_dir)
    log_path.mkdir(exist_ok=True, parents=True)
    
    log_file_path = log_path / log_file
    
    # Create handler
    handler = logging.FileHandler(log_file_path)
    handler.setFormatter(CustomJsonFormatter())
    
    # Setup root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))
    root_logger.addHandler(handler)
    
    # Also add console handler for development
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(
        logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    )
    root_logger.addHandler(console_handler)
    
    return root_logger


def get_logger(name: str) -> logging.Logger:
    """Get logger instance"""
    return logging.getLogger(name)
