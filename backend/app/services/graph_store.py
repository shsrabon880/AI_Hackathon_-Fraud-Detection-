"""Neo4j Graph DB connector syncing Device -> IP -> Institution -> Recipient fraud topology."""

from typing import Any, Dict, List, Optional

from neo4j import GraphDatabase

from app.core.config import get_settings

_NEO4J_DRIVER = None
_NEO4J_URI_CHECKED: Optional[str] = None


def _get_neo4j_driver():
    global _NEO4J_DRIVER, _NEO4J_URI_CHECKED
    settings = get_settings()
    uri = (settings.NEO4J_URI or "").strip()
    if not uri or not (settings.NEO4J_PASSWORD or "").strip():
        return None
    if _NEO4J_URI_CHECKED == uri and _NEO4J_DRIVER is not None:
        return _NEO4J_DRIVER
    try:
        driver = GraphDatabase.driver(uri, auth=(settings.NEO4J_USER, settings.NEO4J_PASSWORD))
        driver.verify_connectivity()
        _NEO4J_DRIVER = driver
        _NEO4J_URI_CHECKED = uri
        return _NEO4J_DRIVER
    except Exception:
        _NEO4J_DRIVER = None
        _NEO4J_URI_CHECKED = uri
        return None


def sync_transactions_to_neo4j(transactions: List[Any]) -> Dict[str, Any]:
    """Push entity-relationship nodes & edges to Neo4j via parameterized Cypher MERGE queries."""
    driver = _get_neo4j_driver()
    if driver is None:
        return {"synced": False, "backend": "networkx_embedded", "nodes_synced": 0}

    settings = get_settings()
    cypher = (
        "UNWIND $rows AS row "
        "MERGE (d:Device {id: 'dev:' + row.device_label}) "
        "SET d.label = row.device_label "
        "MERGE (ip:IPAddress {id: 'ip:' + row.ip_address}) "
        "SET ip.label = row.ip_address "
        "MERGE (src:Institution {id: 'inst:' + row.source_institution}) "
        "SET src.label = row.source_institution "
        "MERGE (rec:Recipient {id: 'rec:' + row.recipient_account}) "
        "SET rec.label = row.recipient_label, rec.risk_score = row.risk_score "
        "MERGE (d)-[:CONNECTED_VIA]->(ip) "
        "MERGE (ip)-[:ACCESSED_ACCOUNT]->(src) "
        "MERGE (src)-[:TRANSFERRED_TO {tx_ref: row.tx_ref, amount: row.amount}]->(rec)"
    )
    rows = [
        {
            "tx_ref": str(tx.tx_ref),
            "amount": float(tx.amount),
            "risk_score": float(tx.risk_score),
            "device_label": str(tx.device_label or "Unknown Device"),
            "ip_address": str(tx.ip_address or "Unknown IP"),
            "source_institution": str(tx.source_institution or "Unknown"),
            "recipient_account": str(tx.recipient_account_masked or "****"),
            "recipient_label": f"{tx.recipient_name} ({tx.recipient_account_masked})",
        }
        for tx in transactions[:100]
    ]
    if not rows:
        return {"synced": True, "backend": "neo4j", "nodes_synced": 0}

    try:
        with driver.session(database=settings.NEO4J_DATABASE) as session:
            session.run(cypher, rows=rows)
        return {"synced": True, "backend": "neo4j", "nodes_synced": len(rows)}
    except Exception:
        return {"synced": False, "backend": "networkx_embedded", "nodes_synced": 0}


def get_graph_db_status() -> Dict[str, Any]:
    """Report active Graph DB backend status."""
    settings = get_settings()
    neo4j_configured = bool((settings.NEO4J_URI or "").strip() and (settings.NEO4J_PASSWORD or "").strip())
    driver = _get_neo4j_driver()
    return {
        "target": "Graph DB",
        "backend": "neo4j" if driver is not None else "networkx_property_graph",
        "neo4j_configured": neo4j_configured,
        "neo4j_connected": driver is not None,
    }
