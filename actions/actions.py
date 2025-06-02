import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List

from rasa_sdk import Action, FormValidationAction
from rasa_sdk import Tracker
from rasa_sdk.executor import CollectingDispatcher
from rasa_sdk.types import DomainDict

DATE_FORMAT = "%Y-%m-%d"

DATE_PATTERN = r"\d{4}-\d{2}-\d{2}"

DB_CONFIG = {
    'host': 'localhost',
    'port': 3306,
    'user': 'root',
    'password': '<PASSWORD>',
    'database': 'test'
}

MESSAGES = {
    'invalid_date': "La date doit être au format AAAA-MM-JJ.",
    'db_unavailable': "Connexion à la base de données non disponible.",
    'event_success': "L'événement a été enregistré avec succès 🎉",
    'fields_reset': "Tous les champs ont été réinitialisés 🔄",
    'out_of_scope': "Je suis désolé, je ne peux pas traiter cela pour le moment 🤔"
}


@dataclass
class Event:
    name: str
    event_date: str
    location: str


class DatabaseService:
    def __init__(self):
        self.connector = None
        try:
            from connector.database_connector import MySQLConnectorBuilder, LogLevel
            self.connector = (
                MySQLConnectorBuilder()
                .database(**DB_CONFIG)
                .pool(size=10, max_overflow=20)
                .security(read_only=False, sensitive_keys=['password'])
                .logging(level=LogLevel.DEBUG)
                .build()
            )
        except ImportError:
            print("DatabaseConnector non disponible. Fonctionnalités de base de données désactivées.")

    def is_available(self) -> bool:
        return self.connector is not None

    def save_event(self, event: Event) -> bool:
        if not self.is_available():
            return False
        try:
            self.connector.insert("events", event.__dict__)
            return True
        except Exception:
            return False


db_service = DatabaseService()


class ValidateEventForm(FormValidationAction):
    def name(self) -> str:
        return "validate_event_form"

    @staticmethod
    def is_valid_date_format(date_str: str) -> bool:
        if not re.fullmatch(DATE_PATTERN, date_str):
            return False
        try:
            datetime.strptime(date_str, DATE_FORMAT)
            return True
        except ValueError:
            return False

    def validate_event_date(
            self,
            slot_value: Any,
            dispatcher: CollectingDispatcher,
            tracker: Tracker,
            domain: DomainDict,
    ) -> Dict[str, Any]:
        if self.is_valid_date_format(slot_value):
            return {"event_date": slot_value}
        dispatcher.utter_message(text=MESSAGES['invalid_date'])
        return {"event_date": None}


class ActionSubmitEventForm(Action):
    def name(self) -> str:
        return "action_submit_event_form"

    def run(
            self,
            dispatcher: CollectingDispatcher,
            tracker: Tracker,
            domain: DomainDict,
    ) -> List[Dict[str, Any]]:
        if not db_service.is_available():
            dispatcher.utter_message(text=MESSAGES['db_unavailable'])
            return []

        event = Event(
            name=tracker.get_slot("name"),
            event_date=tracker.get_slot("event_date"),
            location=tracker.get_slot("location")
        )

        if db_service.save_event(event):
            dispatcher.utter_message(text=MESSAGES['event_success'])
        else:
            dispatcher.utter_message(text=MESSAGES['db_unavailable'])
        return []


class ActionShowEventSummary(Action):
    def name(self) -> str:
        return "action_show_event_summary"

    def run(
            self,
            dispatcher: CollectingDispatcher,
            tracker: Tracker,
            domain: DomainDict,
    ) -> List[Dict[str, Any]]:
        event = Event(
            name=tracker.get_slot("name") or 'Inconnu',
            event_date=tracker.get_slot("event_date") or 'Non précisée',
            location=tracker.get_slot("location") or 'Non indiqué'
        )

        summary = (
            f"📌 Résumé de l'événement :\n"
            f"🧾 Nom : {event.name}\n"
            f"📅 Date : {event.event_date}\n"
            f"📍 Lieu : {event.location}"
        )
        dispatcher.utter_message(text=summary)
        return []
