import logging
import re
from abc import ABC, abstractmethod
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, Generator, List, Optional, Tuple, Union, Iterable, Protocol

from mysql.connector import Error, pooling
from mysql.connector.cursor import MySQLCursor
from mysql.connector.pooling import PooledMySQLConnection


class QueryType(Enum):
    """Types de requêtes SQL."""
    SELECT = "SELECT"
    INSERT = "INSERT"
    UPDATE = "UPDATE"
    DELETE = "DELETE"
    CREATE = "CREATE"
    DROP = "DROP"
    ALTER = "ALTER"
    REPLACE = "REPLACE"


class LogLevel(Enum):
    """Niveaux de logging."""
    DEBUG = logging.DEBUG
    INFO = logging.INFO
    WARNING = logging.WARNING
    ERROR = logging.ERROR
    CRITICAL = logging.CRITICAL


QueryResult = Union[List[Dict[str, Any]], List[Tuple]]
SingleResult = Optional[Union[Dict[str, Any], Tuple]]
QueryParams = Optional[Union[Tuple, Dict, List]]


@dataclass(frozen=True)
class DatabaseConfig:
    """Configuration immutable pour la connexion à la base de données."""
    host: str
    user: str
    password: str
    database: str
    port: int = 3306
    charset: str = 'utf8mb4'
    collation: str = 'utf8mb4_unicode_ci'
    use_unicode: bool = True
    autocommit: bool = True
    extra_params: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Convertit la configuration en dictionnaire pour mysql.connector."""
        config = {
            'host': self.host,
            'user': self.user,
            'password': self.password,
            'database': self.database,
            'port': self.port,
            'charset': self.charset,
            'collation': self.collation,
            'use_unicode': self.use_unicode,
            'autocommit': self.autocommit,
            **self.extra_params
        }
        return config


@dataclass
class PoolConfig:
    """Configuration du pool de connexions."""
    size: int = 5
    max_overflow: int = 10
    pre_ping: bool = True
    recycle_time: int = 3600  # 1 heure
    max_connections: int = 20

    def __post_init__(self):
        if self.size <= 0:
            raise ValueError("La taille du pool doit être positive")
        if self.max_connections < self.size:
            raise ValueError("max_connections doit être >= size")


@dataclass
class SecurityConfig:
    """Configuration de sécurité."""
    read_only: bool = False
    sensitive_keys: List[str] = field(default_factory=lambda: [
        "password", "token", "secret", "key", "passwd", "pwd"
    ])
    max_query_length: int = 10000
    allowed_query_patterns: Optional[List[str]] = None
    blocked_query_patterns: List[str] = field(default_factory=lambda: [
        r";\s*(drop|delete|truncate)\s+",  # Prévient les injections dangereuses
        r"union\s+select",  # Prévient les union-based injections
        r"@@version",  # Prévient la récupération d'informations système
    ])


class LoggerProtocol(Protocol):
    """Protocol pour les loggers personnalisés."""

    def debug(self, msg: str, *args) -> None: ...

    def info(self, msg: str, *args) -> None: ...

    def warning(self, msg: str, *args) -> None: ...

    def error(self, msg: str, *args) -> None: ...

    def critical(self, msg: str, *args) -> None: ...


class DatabaseInterface(ABC):
    """Interface abstraite pour les opérations de base de données."""

    @abstractmethod
    def execute(self, query: str, params: QueryParams = None) -> int:
        """Exécute une requête et retourne le nombre de lignes affectées."""
        pass

    @abstractmethod
    def fetch_one(self, query: str, params: QueryParams = None) -> SingleResult:
        """Récupère un seul résultat."""
        pass

    @abstractmethod
    def fetch_all(self, query: str, params: QueryParams = None) -> QueryResult:
        """Récupère tous les résultats."""
        pass


class QueryValidator:
    """Validateur de requêtes SQL pour la sécurité."""

    def __init__(self, security_config: SecurityConfig):
        self.security_config = security_config
        self._compiled_blocked_patterns = [
            re.compile(pattern, re.IGNORECASE)
            for pattern in security_config.blocked_query_patterns
        ]

    def validate_query(self, query: str) -> None:
        """Valide une requête SQL contre les règles de sécurité."""
        if not query or not query.strip():
            raise ValueError("La requête ne peut pas être vide")

        if len(query) > self.security_config.max_query_length:
            raise ValueError(f"Requête trop longue (max: {self.security_config.max_query_length})")

        # Vérification des patterns bloqués
        for pattern in self._compiled_blocked_patterns:
            if pattern.search(query):
                raise SecurityError(f"Requête bloquée par les règles de sécurité: {pattern.pattern}")

    @staticmethod
    def get_query_type(self, query: str) -> QueryType:
        """Détermine le type de requête SQL."""
        first_word = query.strip().split()[0].upper()
        try:
            return QueryType(first_word)
        except ValueError:
            raise ValueError(f"Type de requête non supporté: {first_word}")

    def is_read_operation(self, query: str) -> bool:
        """Vérifie si la requête est une opération en lecture seule."""
        query_type = self.get_query_type(self=self, query=query)
        return query_type == QueryType.SELECT


class DataSanitizer:
    """Service de nettoyage et masquage des données sensibles."""

    def __init__(self, sensitive_keys: List[str]):
        self.sensitive_keys = [key.lower() for key in sensitive_keys]

    def sanitize_for_logging(self, data: Union[str, Dict[str, Any]]) -> Union[str, Dict[str, Any]]:
        """Masque les données sensibles pour les logs."""
        if isinstance(data, str):
            return self._sanitize_string(data)
        elif isinstance(data, dict):
            return self._sanitize_dict(data)
        return data

    def _sanitize_string(self, text: str) -> str:
        """Masque les valeurs sensibles dans une chaîne."""
        # Pattern simple pour masquer les valeurs après des mots-clés sensibles
        for key in self.sensitive_keys:
            pattern = rf"({key}\s*[=:]\s*)([^\s,;)]+)"
            text = re.sub(pattern, r"\1***", text, flags=re.IGNORECASE)
        return text

    def _sanitize_dict(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Masque les valeurs sensibles dans un dictionnaire."""
        return {
            k: "***" if k.lower() in self.sensitive_keys else v
            for k, v in data.items()
        }


class DatabaseLogger:
    """Service de logging spécialisé pour les bases de données."""

    def __init__(self, database_name: str, level: LogLevel = LogLevel.INFO):
        self.logger = self._setup_logger(database_name, level)
        self.sanitizer = DataSanitizer(['password', 'token', 'secret'])

    @staticmethod
    def _setup_logger(self, database_name: str, level: LogLevel) -> logging.Logger:
        """Configure le logger."""
        logger_name = f"MySQL.{database_name}"
        logger = logging.getLogger(logger_name)
        logger.setLevel(level.value)

        if not logger.handlers:
            handler = logging.StreamHandler()
            formatter = logging.Formatter(
                '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
            )
            handler.setFormatter(formatter)
            logger.addHandler(handler)
            logger.propagate = False

        return logger

    def log_query(self, level: LogLevel, query: str, params: QueryParams = None):
        """Log une requête SQL de manière sécurisée."""
        sanitized_query = self.sanitizer.sanitize_for_logging(query)
        if params:
            sanitized_params = self.sanitizer.sanitize_for_logging(str(params))
            message = f"Query: {sanitized_query} | Params: {sanitized_params}"
        else:
            message = f"Query: {sanitized_query}"

        self.logger.log(level.value, message)

    def log_connection_event(self, event: str, **kwargs):
        """Log les événements de connexion."""
        sanitized_kwargs = self.sanitizer.sanitize_for_logging(kwargs)
        self.logger.info(f"Connection Event: {event} | Details: {sanitized_kwargs}")


class DatabaseError(Exception):
    """Exception de base pour les erreurs de base de données."""
    pass


class SecurityError(DatabaseError):
    """Exception pour les violations de sécurité."""
    pass


class ConnectionPoolError(DatabaseError):
    """Exception pour les erreurs de pool de connexions."""
    pass


class ReadOnlyError(SecurityError):
    """Exception pour les tentatives d'écriture en mode lecture seule."""
    pass


# ============================================================================
# Connecteur principal
# ============================================================================

class MySQLConnector(DatabaseInterface):
    """
    Connecteur MySQL avancé avec architecture modulaire.

    Features:
    - Pool de connexions thread-safe avec configuration avancée
    - Transactions ACID explicites avec rollback automatique
    - Protection robuste contre les injections SQL
    - Logging structuré avec masquage des données sensibles
    - Validation des requêtes et contrôles de sécurité
    - Mode lecture seule configurable
    - Gestion automatique des ressources
    - Pattern Context Manager pour les connexions et transactions
    """

    def __init__(
            self,
            db_config: DatabaseConfig,
            pool_config: PoolConfig = None,
            security_config: SecurityConfig = None,
            log_level: LogLevel = LogLevel.INFO,
            custom_logger: Optional[LoggerProtocol] = None
    ):
        """
        Initialise le connecteur MySQL.

        Args:
            db_config: Configuration de la base de données
            pool_config: Configuration du pool de connexions
            security_config: Configuration de sécurité
            log_level: Niveau de logging
            custom_logger: Logger personnalisé (optionnel)
        """
        self.db_config = db_config
        self.pool_config = pool_config or PoolConfig()
        self.security_config = security_config or SecurityConfig()

        # Services
        self.logger = custom_logger or DatabaseLogger(db_config.database, log_level)
        self.validator = QueryValidator(self.security_config)
        self.sanitizer = DataSanitizer(self.security_config.sensitive_keys)

        # Pool de connexions
        self.connection_pool = self._initialize_pool()

        self.logger.log_connection_event("initialized",
                                         database=db_config.database,
                                         pool_size=self.pool_config.size)

    def _initialize_pool(self) -> pooling.MySQLConnectionPool:
        """Initialise le pool de connexions avec gestion d'erreurs."""
        try:
            pool_config = {
                **self.db_config.to_dict(),
                'pool_size': self.pool_config.size,
                'pool_name': f'{self.db_config.database}_pool_{id(self)}',
            }

            pool = pooling.MySQLConnectionPool(**pool_config)

            # Test de la connexion
            with pool.get_connection() as test_conn:
                test_conn.ping(reconnect=True, attempts=3)

            self.logger.log_connection_event("pool_created",
                                             pool_size=self.pool_config.size)
            return pool

        except Error as err:
            error_msg = f"Échec d'initialisation du pool: {err}"
            self.logger.logger.critical(error_msg)
            raise ConnectionPoolError(error_msg) from err

    @contextmanager
    def connection(self) -> Generator[PooledMySQLConnection, None, None]:
        """Context manager pour une connexion sécurisée."""
        conn = None
        try:
            conn = self.connection_pool.get_connection()
            conn.ping(reconnect=True)
            yield conn
        except Error as err:
            if conn:
                conn.rollback()
            self.logger.logger.error(f"Erreur de connexion: {err}")
            raise DatabaseError(f"Erreur de connexion: {err}") from err
        finally:
            if conn:
                conn.close()

    @contextmanager
    def cursor(
            self,
            dictionary: bool = True,
            buffered: bool = True,
            connection: Optional[PooledMySQLConnection] = None
    ) -> Generator[MySQLCursor, None, None]:
        """
        Context manager pour un curseur optimisé.

        Args:
            dictionary: Retourne les résultats sous forme de dictionnaire
            buffered: Bufferise les résultats
            connection: Connexion existante (optionnelle)
        """
        if connection:
            cursor = connection.cursor(dictionary=dictionary, buffered=buffered)
            try:
                yield cursor
            finally:
                cursor.close()
        else:
            with self.connection() as conn:
                cursor = conn.cursor(dictionary=dictionary, buffered=buffered)
                try:
                    yield cursor
                except Error as err:
                    self.logger.logger.error(f"Erreur SQL: {err}")
                    raise DatabaseError(f"Erreur SQL: {err}") from err
                finally:
                    cursor.close()

    @contextmanager
    def transaction(self) -> Generator[PooledMySQLConnection, None, None]:
        """Context manager pour transactions ACID explicites."""
        with self.connection() as conn:
            original_autocommit = conn.autocommit
            conn.autocommit = False
            try:
                yield conn
                conn.commit()
                self.logger.logger.debug("Transaction validée")
            except Exception as err:
                conn.rollback()
                self.logger.logger.error(f"Transaction annulée: {err}")
                raise
            finally:
                conn.autocommit = original_autocommit

    def _validate_and_check_permissions(self, query: str) -> None:
        """Valide la requête et vérifie les permissions."""
        self.validator.validate_query(query)

        if self.security_config.read_only and not self.validator.is_read_operation(query):
            raise ReadOnlyError("Opération d'écriture interdite en mode lecture seule")

    def execute(self, query: str, params: QueryParams = None, multi: bool = False) -> int:
        """
        Exécute une commande SQL avec protection complète.

        Args:
            query: Requête SQL paramétrée
            params: Paramètres de la requête
            multi: Exécution de multiples requêtes

        Returns:
            Nombre de lignes affectées
        """
        self._validate_and_check_permissions(query)
        self.logger.log_query(LogLevel.DEBUG, query, params)

        with self.cursor() as cursor:
            if multi:
                cursor.execute(query, params)
                rowcount = sum((res.rowcount or 0) for res in cursor if hasattr(res, "rowcount"))
            else:
                cursor.execute(query, params)
                rowcount = cursor.rowcount or 0

            self.logger.logger.debug(f"Lignes affectées: {rowcount}")
            return rowcount

    def fetch_one(self, query: str, params: QueryParams = None) -> SingleResult:
        """Récupère un seul résultat de manière sécurisée."""
        self._validate_and_check_permissions(query)
        self.logger.log_query(LogLevel.DEBUG, query, params)

        with self.cursor() as cursor:
            cursor.execute(query, params)
            result = cursor.fetchone()
            self.logger.logger.debug(f"Résultat unique récupéré: {'Oui' if result else 'Non'}")
            return result

    def fetch_all(self, query: str, params: QueryParams = None) -> QueryResult:
        """Récupère tous les résultats de manière optimisée."""
        self._validate_and_check_permissions(query)
        self.logger.log_query(LogLevel.DEBUG, query, params)

        with self.cursor() as cursor:
            cursor.execute(query, params)
            results = cursor.fetchall()
            self.logger.logger.debug(f"Résultats récupérés: {len(results)}")
            return results

    def insert(self, query: str, params: QueryParams = None) -> int:
        """
        Exécute une insertion sécurisée et retourne l'ID.

        Args:
            query: Requête INSERT paramétrée
            params: Paramètres de la requête

        Returns:
            Dernier ID inséré
        """
        self._validate_and_check_permissions(query)

        if not query.strip().upper().startswith('INSERT'):
            raise ValueError("Cette méthode est réservée aux requêtes INSERT")

        self.logger.log_query(LogLevel.DEBUG, query, params)

        with self.cursor() as cursor:
            cursor.execute(query, params)
            last_id = cursor.lastrowid or 0
            self.logger.logger.debug(f"ID inséré: {last_id}")
            return last_id

    def executemany(self, query: str, params: Iterable[Union[Tuple, Dict]]) -> int:
        """
        Exécution par lot optimisée pour les performances.

        Args:
            query: Requête SQL paramétrée
            params: Séquence de paramètres

        Returns:
            Nombre total de lignes affectées
        """
        params_list = list(params)  # Convertir en liste pour compter

        self._validate_and_check_permissions(query)
        self.logger.logger.debug(f"EXECUTEMANY: {len(params_list)} entrées")

        with self.cursor() as cursor:
            cursor.executemany(query, params_list)
            rowcount = cursor.rowcount or 0
            self.logger.logger.debug(f"Lignes affectées (batch): {rowcount}")
            return rowcount

    def execute_transaction(self, operations: List[Tuple[str, QueryParams]]) -> List[Any]:
        """
        Exécute plusieurs opérations dans une transaction atomique.

        Args:
            operations: Liste de tuples (query, params)

        Returns:
            Liste des résultats de chaque opération
        """
        results = []

        with self.transaction() as conn:
            for query, params in operations:
                self._validate_and_check_permissions(query)

                with self.cursor(connection=conn) as cursor:
                    cursor.execute(query, params)

                    if self.validator.is_read_operation(query):
                        results.append(cursor.fetchall())
                    else:
                        results.append(cursor.rowcount or 0)

        self.logger.logger.info(f"Transaction de {len(operations)} opérations réussie")
        return results

    def health_check(self) -> Dict[str, Any]:
        """Vérifie l'état de santé de la connexion."""
        try:
            with self.connection() as conn:
                conn.ping(reconnect=True)

            return {
                'status': 'healthy',
                'database': self.db_config.database,
                'pool_size': self.pool_config.size,
                'read_only': self.security_config.read_only
            }
        except Exception as err:
            return {
                'status': 'unhealthy',
                'error': str(err),
                'database': self.db_config.database
            }

    def close(self) -> None:
        """Ferme proprement le pool de connexions."""
        if hasattr(self, 'connection_pool') and self.connection_pool:
            try:
                self.connection_pool.close()
                self.logger.log_connection_event("pool_closed")
            except Exception as err:
                self.logger.logger.error(f"Erreur lors de la fermeture: {err}")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


class MySQLConnectorBuilder:
    """Builder pour créer des instances de MySQLConnector avec une configuration fluide."""

    def __init__(self):
        self._db_config = None
        self._pool_config = PoolConfig()
        self._security_config = SecurityConfig()
        self._log_level = LogLevel.INFO
        self._custom_logger = None

    def database(self, host: str, user: str, password: str, database: str,
                 port: int = 3306, **kwargs) -> 'MySQLConnectorBuilder':
        """Configure la base de données."""
        self._db_config = DatabaseConfig(
            host=host, user=user, password=password,
            database=database, port=port, extra_params=kwargs
        )
        return self

    def pool(self, size: int = 5, max_overflow: int = 10, **kwargs) -> 'MySQLConnectorBuilder':
        """Configure le pool de connexions."""
        self._pool_config = PoolConfig(size=size, max_overflow=max_overflow, **kwargs)
        return self

    def security(self, read_only: bool = False, sensitive_keys: List[str] = None,
                 **kwargs) -> 'MySQLConnectorBuilder':
        """Configure la sécurité."""
        self._security_config = SecurityConfig(
            read_only=read_only,
            sensitive_keys=sensitive_keys or self._security_config.sensitive_keys,
            **kwargs
        )
        return self

    def logging(self, level: LogLevel = LogLevel.INFO,
                custom_logger: Optional[LoggerProtocol] = None) -> 'MySQLConnectorBuilder':
        """Configure le logging."""
        self._log_level = level
        self._custom_logger = custom_logger
        return self

    def build(self) -> MySQLConnector:
        """Construit l'instance MySQLConnector."""
        if not self._db_config:
            raise ValueError("Configuration de base de données requise")

        return MySQLConnector(
            db_config=self._db_config,
            pool_config=self._pool_config,
            security_config=self._security_config,
            log_level=self._log_level,
            custom_logger=self._custom_logger
        )
