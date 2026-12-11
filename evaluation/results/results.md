# DevMind AI – evaluation results

Generated 2026-12-11 19:04 UTC by `evaluation/run_evaluation.py`. Similarity threshold 0.35, K = 5.

## Experiment 1 – Retrieval: vector-only vs. graph-augmented

Precision, recall and MRR of the code put in the LLM's context. *Context* is the average number of
chunks; *P* and *R* are measured over the whole context. The graph version keeps the vector
top-5 in front, so @5 it only differs when the similarity threshold left fewer than 5 chunks
and graph chunks fill the free places. Its gain shows in *R*, the recall of the whole context.

| Dataset | Questions | Method | Context | P@5 | R@5 | MRR | P | R |
|---|---|---|---|---|---|---|---|---|
| library-demo | 8 | vector top-5 (mid-sem) | 4.5 | 0.38 | 0.55 | 0.68 | 0.43 | 0.55 |
| library-demo | 8 | vector top-9 (same budget) | 5.8 | 0.38 | 0.55 | 0.68 | 0.42 | 0.64 |
| library-demo | 8 | vector top-5 + graph (end-sem) | 7.6 | 0.42 | 0.61 | 0.68 | 0.41 | 0.82 |
| shop-demo | 8 | vector top-5 (mid-sem) | 4.0 | 0.38 | 0.60 | 0.88 | 0.41 | 0.60 |
| shop-demo | 8 | vector top-9 (same budget) | 5.9 | 0.38 | 0.60 | 0.88 | 0.38 | 0.69 |
| shop-demo | 8 | vector top-5 + graph (end-sem) | 5.2 | 0.40 | 0.62 | 0.88 | 0.42 | 0.75 |
| spring-petclinic | 10 | vector top-5 (mid-sem) | 5.0 | 0.40 | 0.60 | 0.65 | 0.40 | 0.60 |
| spring-petclinic | 10 | vector top-9 (same budget) | 8.6 | 0.40 | 0.60 | 0.67 | 0.29 | 0.72 |
| spring-petclinic | 10 | vector top-5 + graph (end-sem) | 7.9 | 0.40 | 0.60 | 0.66 | 0.37 | 0.78 |
| **All** | 26 | vector top-5 (mid-sem) | 4.5 | 0.38 | 0.59 | 0.73 | 0.41 | 0.59 |
| **All** | 26 | vector top-9 (same budget) | 6.9 | 0.38 | 0.59 | 0.73 | 0.36 | 0.68 |
| **All** | 26 | vector top-5 + graph (end-sem) | 7.0 | 0.41 | 0.61 | 0.73 | 0.39 | 0.78 |

## Experiment 2 – Change impact analysis

Ranked list of affected code vs. the dependents traced by hand. *Listed* is the average list
length; *P* and *R* are over the whole list (the vector baseline always lists 5). Many functions
have fewer than 5 real dependents, so *Best P@5* is the highest P@5 any method could reach.

| Dataset | Targets | Method | Listed | P@5 (Best P@5) | R@5 | MRR | P | R |
|---|---|---|---|---|---|---|---|---|
| library-demo | 14 | vector similarity (no graph) | 5.0 | 0.33 (0.81) | 0.35 | 0.48 | 0.33 | 0.35 |
| library-demo | 14 | graph impact analysis | 5.8 | 0.81 (0.81) | 0.79 | 1.00 | 1.00 | 1.00 |
| shop-demo | 12 | vector similarity (no graph) | 5.0 | 0.25 (0.63) | 0.34 | 0.36 | 0.25 | 0.34 |
| shop-demo | 12 | graph impact analysis | 3.6 | 0.63 (0.63) | 0.94 | 1.00 | 1.00 | 1.00 |
| spring-petclinic | 14 | vector similarity (no graph) | 5.0 | 0.36 (0.69) | 0.49 | 0.40 | 0.36 | 0.49 |
| spring-petclinic | 14 | graph impact analysis | 6.9 | 0.64 (0.69) | 0.77 | 1.00 | 0.94 | 1.00 |
| **All** | 40 | vector similarity (no graph) | 5.0 | 0.32 (0.72) | 0.40 | 0.42 | 0.32 | 0.40 |
| **All** | 40 | graph impact analysis | 5.5 | 0.70 (0.72) | 0.83 | 1.00 | 0.98 | 1.00 |

## Where the graph helped or missed

### library-demo

- Retrieval, *How is the late fine for a loan calculated?*: the graph added Book.getDailyFine, Loan.daysOverdue, PremiumFinePolicy.fineFor
- Retrieval, *What happens when a member returns a book?*: the graph added LoanService.returnBook
- Retrieval, *How are overdue reminders sent?*: the graph added Loan.daysOverdue
- Retrieval, *How does the monthly report compute expected fines?*: the graph added fine_for
- Retrieval, *How much does a member owe in total?*: the graph added FineCalculator.calculateFine, FineCalculator.totalFines, LoanService.loansOf

### shop-demo

- Retrieval, *What happens when a customer places an order?*: the graph added CheckoutService.checkout
- Retrieval, *How is the revenue in the sales report computed?*: the graph added order_value
- Retrieval, *What does the invoice text contain?*: the graph added CartItem.label, PriceCalculator.calculateTotal

### spring-petclinic

- Retrieval, *How is a new visit booked for a pet?*: the graph added Owner.addVisit, VisitController.loadPetWithVisit
- Retrieval, *How is a pet validated before it is saved?*: the graph added PetValidator.validate
- Retrieval, *How are duplicate pet names for the same owner prevented?*: the graph added PetController.processCreationForm, PetController.processUpdateForm
- Retrieval, *How is the owner details page shown?*: the graph added OwnerRepository.findById
- Impact of `Owner.getPet(Integer)`: listed but not in the ground truth: ClinicServiceTests.shouldAllowSamePetNameForDifferentOwners (src/test/java/org/springframework/samples/petclinic/service/ClinicServiceTests.java:279), PetClinicConcurrencyTests.testDuplicatePetNameRaceConditionIsBlocked (src/test/java/org/springframework/samples/petclinic/PetClinicConcurrencyTests.java:35), OwnerControllerTests.setup (src/test/java/org/springframework/samples/petclinic/owner/OwnerControllerTests.java:92), ClinicServiceTests.shouldInsertPetIntoDatabaseAndGenerateId (src/test/java/org/springframework/samples/petclinic/service/ClinicServiceTests.java:157)
- Impact of `Owner.getPet(String, boolean)`: listed but not in the ground truth: Owner.addVisit (src/main/java/org/springframework/samples/petclinic/owner/Owner.java:176), PetController.updatePetDetails (src/main/java/org/springframework/samples/petclinic/owner/PetController.java:186), ClinicServiceTests.shouldUpdatePetName (src/test/java/org/springframework/samples/petclinic/service/ClinicServiceTests.java:185), PetController.findPet (src/main/java/org/springframework/samples/petclinic/owner/PetController.java:75), VisitController.loadPetWithVisit (src/main/java/org/springframework/samples/petclinic/owner/VisitController.java:63), ClinicServiceTests.shouldAddNewVisitForPet (src/test/java/org/springframework/samples/petclinic/service/ClinicServiceTests.java:217), ClinicServiceTests.shouldFindVisitsByPetId (src/test/java/org/springframework/samples/petclinic/service/ClinicServiceTests.java:237), VisitController.processNewVisitForm (src/main/java/org/springframework/samples/petclinic/owner/VisitController.java:97)

