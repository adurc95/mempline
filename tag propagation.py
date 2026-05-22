import json
from pathlib import Path
from collections import defaultdict
import numpy as np
import networkx as nx


class TagPropagationService:
    def __init__(
        self,
        graph_json_path,
        manual_tags_json_path,
        output_json_path="propagated_tags.json",
        iterations=3,
        min_edge_weight=0.3,
        keep_top_tags_per_image=5,
        min_confidence=0.15,
        anchor_confidence=1.0,
    ):
        self.graph_json_path = Path(graph_json_path)
        self.manual_tags_json_path = Path(manual_tags_json_path)
        self.output_json_path = Path(output_json_path)

        self.iterations = iterations
        self.min_edge_weight = min_edge_weight
        self.keep_top_tags_per_image = keep_top_tags_per_image
        self.min_confidence = min_confidence
        self.anchor_confidence = anchor_confidence

        self.graph = None
        self.manual_tags = {}

        self.node_list = []
        self.node_to_idx = {}

        self.tag_list = []
        self.tag_to_idx = {}

        self.anchor_indices = set()

    # --------------------------------------------------
    # Public API
    # --------------------------------------------------

    def run(self):
        self._load_graph()
        self._load_manual_tags()
        self._prepare_mappings()

        confidence_matrix = self._build_initial_confidence_matrix()

        for _ in range(self.iterations):
            confidence_matrix = self._propagate_once(confidence_matrix)
            confidence_matrix = self._restore_anchor_tags(confidence_matrix)
            confidence_matrix = self._filter_confidence_matrix(confidence_matrix)

        propagated_tags = self._build_output(confidence_matrix)

        self._save_output(propagated_tags)

        return propagated_tags

    # --------------------------------------------------
    # Loading
    # --------------------------------------------------

    def _load_graph(self):
        with open(self.graph_json_path, "r", encoding="utf-8") as file:
            graph_data = json.load(file)

        self.graph = nx.node_link_graph(graph_data, edges="links")

        for _, _, edge_data in self.graph.edges(data=True):
            if "weight" in edge_data:
                edge_data["weight"] = float(edge_data["weight"])
            else:
                edge_data["weight"] = 1.0

    def _load_manual_tags(self):
        with open(self.manual_tags_json_path, "r", encoding="utf-8") as file:
            raw_data = json.load(file)

        cleaned = {}

        for image_name, tag_data in raw_data.items():
            image_key = self._normalize_image_name(image_name)

            tags = []

            for tag in tag_data.get("general_tags", []):
                tags.append(str(tag).strip().lower())

            for face_tag in tag_data.get("face_tags", []):
                name = face_tag.get("name")
                if name:
                    tags.append(str(name).strip().lower())

            cleaned[image_key] = sorted(set(tags))

        self.manual_tags = cleaned

    # --------------------------------------------------
    # Setup
    # --------------------------------------------------

    def _prepare_mappings(self):
        self.node_list = [self._normalize_image_name(node) for node in self.graph.nodes()]
        self.node_to_idx = {
            image_name: idx
            for idx, image_name in enumerate(self.node_list)
        }

        all_tags = set()

        for image_name, tags in self.manual_tags.items():
            if image_name not in self.node_to_idx:
                print(f"[WARNING] Tagged image not found in graph: {image_name}")
                continue

            self.anchor_indices.add(self.node_to_idx[image_name])
            all_tags.update(tags)

        self.tag_list = sorted(all_tags)
        self.tag_to_idx = {
            tag: idx
            for idx, tag in enumerate(self.tag_list)
        }

    def _build_initial_confidence_matrix(self):
        confidence_matrix = np.zeros((len(self.node_list), len(self.tag_list)))

        for image_name, tags in self.manual_tags.items():
            if image_name not in self.node_to_idx:
                continue

            image_idx = self.node_to_idx[image_name]

            for tag in tags:
                tag_idx = self.tag_to_idx[tag]
                confidence_matrix[image_idx, tag_idx] = self.anchor_confidence

        return confidence_matrix

    # --------------------------------------------------
    # Propagation
    # --------------------------------------------------

    def _propagate_once(self, confidence_matrix):
        new_confidence = np.zeros_like(confidence_matrix)

        for image_name in self.node_list:
            image_idx = self.node_to_idx[image_name]

            weighted_sum = np.zeros(len(self.tag_list))
            total_weight = 0.0

            for neighbor_name, edge_data in self.graph[image_name].items():
                neighbor_key = self._normalize_image_name(neighbor_name)

                if neighbor_key not in self.node_to_idx:
                    continue

                weight = float(edge_data.get("weight", 1.0))

                if weight < self.min_edge_weight:
                    continue

                neighbor_idx = self.node_to_idx[neighbor_key]

                weighted_sum += confidence_matrix[neighbor_idx] * weight
                total_weight += weight

            if total_weight > 0:
                new_confidence[image_idx] = weighted_sum / total_weight

        return new_confidence

    def _restore_anchor_tags(self, confidence_matrix):
        for image_name, tags in self.manual_tags.items():
            if image_name not in self.node_to_idx:
                continue

            image_idx = self.node_to_idx[image_name]

            for tag in tags:
                tag_idx = self.tag_to_idx[tag]
                confidence_matrix[image_idx, tag_idx] = self.anchor_confidence

        return confidence_matrix

    def _filter_confidence_matrix(self, confidence_matrix):
        filtered = np.zeros_like(confidence_matrix)

        for image_idx, row in enumerate(confidence_matrix):
            valid_tag_indices = np.where(row >= self.min_confidence)[0]

            if len(valid_tag_indices) == 0:
                continue

            sorted_indices = sorted(
                valid_tag_indices,
                key=lambda tag_idx: row[tag_idx],
                reverse=True,
            )

            selected_indices = sorted_indices[:self.keep_top_tags_per_image]

            for tag_idx in selected_indices:
                filtered[image_idx, tag_idx] = row[tag_idx]

        return filtered

    # --------------------------------------------------
    # Output
    # --------------------------------------------------

    def _build_output(self, confidence_matrix):
        result = {}

        for image_idx, image_name in enumerate(self.node_list):
            tags = []

            for tag_idx, confidence in enumerate(confidence_matrix[image_idx]):
                if confidence <= 0:
                    continue

                tags.append({
                    "tag": self.tag_list[tag_idx],
                    "confidence": round(float(confidence), 4),
                    "source": "manual" if image_idx in self.anchor_indices else "propagated"
                })

            tags = sorted(
                tags,
                key=lambda item: item["confidence"],
                reverse=True,
            )

            result[image_name] = tags

        return result

    def _save_output(self, propagated_tags):
        with open(self.output_json_path, "w", encoding="utf-8") as file:
            json.dump(propagated_tags, file, indent=4, ensure_ascii=False)

    # --------------------------------------------------
    # Helpers
    # --------------------------------------------------

    @staticmethod
    def _normalize_image_name(image_path):
        return Path(str(image_path)).name.strip().lower()


if __name__ == "__main__":
    service = TagPropagationService(
        graph_json_path="graph_20260424_124653.json",
        manual_tags_json_path="manual_tags.json",
        output_json_path="propagated_tags.json",
        iterations=3,
        min_edge_weight=0.3,
        keep_top_tags_per_image=5,
        min_confidence=0.15,
    )

    result = service.run()

    print("Tag propagation complete.")
    print(f"Images processed: {len(result)}")